import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal
from app.db import get_db
from app.models.conversation import Conversation
from app.models.ticket import Ticket, TicketComment
from app.models.user import User
from app.schemas.ticket import TicketCommentCreate, TicketCommentOut, TicketCreate, TicketOut, TicketUpdate
from app.services.audit import record_event
from app.services.notifications import notify

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


async def _serialize(db: AsyncSession, ticket: Ticket) -> TicketOut:
    await db.refresh(ticket)
    requester = await db.get(User, ticket.requester_id)
    comments = (
        (
            await db.execute(
                select(TicketComment).where(TicketComment.ticket_id == ticket.id).order_by(TicketComment.created_at)
            )
        )
        .scalars()
        .all()
    )
    comment_out = []
    for c in comments:
        author = await db.get(User, c.author_id)
        comment_out.append(
            TicketCommentOut(
                id=c.id,
                author_id=c.author_id,
                author_name=author.full_name if author else "(deleted user)",
                content=c.content,
                created_at=c.created_at,
            )
        )

    return TicketOut(
        id=ticket.id,
        requester_id=ticket.requester_id,
        requester_name=requester.full_name if requester else "(deleted user)",
        subject=ticket.subject,
        description=ticket.description,
        attempted_steps=ticket.attempted_steps,
        status=ticket.status,
        assigned_to=ticket.assigned_to,
        resolution_note=ticket.resolution_note,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        comments=comment_out,
    )


def _can_access(principal: Principal, ticket: Ticket) -> bool:
    return principal.is_admin or ticket.requester_id == principal.user.id or ticket.assigned_to == principal.user.id


def _can_manage(principal: Principal) -> bool:
    # "Support staff" in this stage is any administrator. A dedicated support role can be split out
    # later without changing this call site.
    return principal.is_admin


@router.post("", response_model=TicketOut, status_code=201)
async def create_ticket(
    payload: TicketCreate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TicketOut:
    existing = (
        await db.execute(
            select(Ticket).where(
                Ticket.requester_id == principal.user.id, Ticket.idempotency_key == payload.idempotency_key
            )
        )
    ).scalar_one_or_none()
    if existing:
        return await _serialize(db, existing)

    if payload.source_conversation_id:
        conversation = await db.get(Conversation, payload.source_conversation_id)
        if not conversation or conversation.user_id != principal.user.id:
            raise HTTPException(400, "That conversation does not belong to you.")

    ticket = Ticket(
        org_id=principal.user.org_id,
        requester_id=principal.user.id,
        subject=payload.subject,
        description=payload.description,
        attempted_steps=payload.attempted_steps,
        source_conversation_id=payload.source_conversation_id,
        idempotency_key=payload.idempotency_key,
    )
    db.add(ticket)
    await db.flush()

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="ticket.created",
        object_type="ticket", object_id=str(ticket.id), metadata={"subject": ticket.subject},
    )
    await db.commit()
    return await _serialize(db, ticket)


@router.get("", response_model=list[TicketOut])
async def list_tickets(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[TicketOut]:
    stmt = select(Ticket).where(Ticket.org_id == principal.user.org_id)
    if not principal.is_admin:
        stmt = stmt.where(or_(Ticket.requester_id == principal.user.id, Ticket.assigned_to == principal.user.id))
    stmt = stmt.order_by(Ticket.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [await _serialize(db, t) for t in rows]


async def _get_ticket(db: AsyncSession, principal: Principal, ticket_id: uuid.UUID) -> Ticket:
    ticket = await db.get(Ticket, ticket_id)
    if not ticket or ticket.org_id != principal.user.org_id:
        raise HTTPException(404, "Ticket not found.")
    if not _can_access(principal, ticket):
        raise HTTPException(403, "You do not have access to this ticket.")
    return ticket


@router.get("/{ticket_id}", response_model=TicketOut)
async def get_ticket(
    ticket_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> TicketOut:
    ticket = await _get_ticket(db, principal, ticket_id)
    return await _serialize(db, ticket)


@router.post("/{ticket_id}/comments", response_model=TicketOut, status_code=201)
async def add_comment(
    ticket_id: uuid.UUID,
    payload: TicketCommentCreate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TicketOut:
    ticket = await _get_ticket(db, principal, ticket_id)
    db.add(TicketComment(ticket_id=ticket.id, author_id=principal.user.id, content=payload.content))

    notify_target = ticket.requester_id if principal.user.id != ticket.requester_id else ticket.assigned_to
    if notify_target:
        await notify(
            db,
            org_id=principal.user.org_id,
            user_id=notify_target,
            type="ticket.comment",
            title=f"New comment on: {ticket.subject}",
            body=payload.content[:200],
            link=f"/it-support?ticket={ticket.id}",
        )

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="ticket.commented",
        object_type="ticket", object_id=str(ticket.id),
    )
    await db.commit()
    return await _serialize(db, ticket)


@router.patch("/{ticket_id}", response_model=TicketOut)
async def update_ticket(
    ticket_id: uuid.UUID,
    payload: TicketUpdate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TicketOut:
    ticket = await _get_ticket(db, principal, ticket_id)
    if not _can_manage(principal):
        raise HTTPException(403, "Only support staff can update ticket status or assignment.")

    status_changed = payload.status is not None and payload.status != ticket.status
    if payload.status is not None:
        ticket.status = payload.status
    if payload.assigned_to is not None:
        ticket.assigned_to = payload.assigned_to
    if payload.resolution_note is not None:
        ticket.resolution_note = payload.resolution_note

    if status_changed:
        await notify(
            db,
            org_id=principal.user.org_id,
            user_id=ticket.requester_id,
            type="ticket.status_changed",
            title=f"Ticket update: {ticket.subject}",
            body=f"Status changed to {ticket.status.value.replace('_', ' ')}.",
            link=f"/it-support?ticket={ticket.id}",
        )

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="ticket.updated",
        object_type="ticket", object_id=str(ticket.id),
        metadata={"status": ticket.status.value, "assigned_to": str(ticket.assigned_to) if ticket.assigned_to else None},
    )
    await db.commit()
    return await _serialize(db, ticket)
