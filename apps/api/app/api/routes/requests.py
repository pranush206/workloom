import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal
from app.db import get_db
from app.models.department import UserDepartment
from app.models.enums import RequestStatus
from app.models.request import Request
from app.models.user import User
from app.schemas.request import RequestCreate, RequestDecision, RequestOut
from app.services.audit import record_event
from app.services.notifications import notify
from app.services.workflow import resolve_approver

router = APIRouter(prefix="/api/requests", tags=["requests"])


def _can_decide(principal: Principal, req: Request) -> bool:
    if req.requester_id == principal.user.id:
        return False  # never allowed to approve your own request
    if principal.is_admin:
        return True
    return req.approver_id is not None and req.approver_id == principal.user.id


def _can_fulfill(principal: Principal, req: Request) -> bool:
    if req.status != RequestStatus.APPROVED:
        return False
    if principal.is_admin:
        return True
    return req.approver_id is not None and req.approver_id == principal.user.id


async def _serialize(db: AsyncSession, principal: Principal, req: Request) -> RequestOut:
    await db.refresh(req)
    requester = await db.get(User, req.requester_id)
    return RequestOut(
        id=req.id,
        requester_id=req.requester_id,
        requester_name=requester.full_name if requester else "(deleted user)",
        department_id=req.department_id,
        request_type=req.request_type,
        title=req.title,
        details=req.details,
        status=req.status,
        approver_id=req.approver_id,
        decided_by=req.decided_by,
        decided_at=req.decided_at,
        decision_note=req.decision_note,
        fulfilled_by=req.fulfilled_by,
        fulfilled_at=req.fulfilled_at,
        fulfillment_note=req.fulfillment_note,
        created_at=req.created_at,
        updated_at=req.updated_at,
        can_decide=_can_decide(principal, req),
        can_fulfill=_can_fulfill(principal, req),
    )


@router.post("", response_model=RequestOut, status_code=201)
async def create_request(
    payload: RequestCreate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> RequestOut:
    existing = (
        await db.execute(
            select(Request).where(
                Request.requester_id == principal.user.id, Request.idempotency_key == payload.idempotency_key
            )
        )
    ).scalar_one_or_none()
    if existing:
        return await _serialize(db, principal, existing)

    department_id = next(iter(principal.member_department_ids), None)
    approver_id = await resolve_approver(db, principal.user, department_id)

    req = Request(
        org_id=principal.user.org_id,
        requester_id=principal.user.id,
        department_id=department_id,
        request_type=payload.request_type,
        title=payload.title,
        details=payload.details,
        status=RequestStatus.PENDING_APPROVAL,
        approver_id=approver_id,
        idempotency_key=payload.idempotency_key,
    )
    db.add(req)
    await db.flush()

    if approver_id:
        await notify(
            db,
            org_id=principal.user.org_id,
            user_id=approver_id,
            type="request.pending_approval",
            title=f"Approval needed: {req.title}",
            body=f"{principal.user.full_name} requested {req.request_type}: {req.title}",
            link=f"/requests?id={req.id}",
        )

    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="request.created",
        object_type="request",
        object_id=str(req.id),
        metadata={"type": req.request_type, "title": req.title, "approver_id": str(approver_id) if approver_id else None},
    )
    await db.commit()
    return await _serialize(db, principal, req)


@router.get("", response_model=list[RequestOut])
async def list_requests(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[RequestOut]:
    stmt = select(Request).where(Request.org_id == principal.user.org_id)
    if not principal.is_admin:
        stmt = stmt.where(or_(Request.requester_id == principal.user.id, Request.approver_id == principal.user.id))
    stmt = stmt.order_by(Request.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [await _serialize(db, principal, r) for r in rows]


async def _get_request(db: AsyncSession, principal: Principal, request_id: uuid.UUID) -> Request:
    req = await db.get(Request, request_id)
    if not req or req.org_id != principal.user.org_id:
        raise HTTPException(404, "Request not found.")
    if not principal.is_admin and req.requester_id != principal.user.id and req.approver_id != principal.user.id:
        raise HTTPException(403, "You do not have access to this request.")
    return req


@router.post("/{request_id}/approve", response_model=RequestOut)
async def approve_request(
    request_id: uuid.UUID,
    payload: RequestDecision,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> RequestOut:
    req = await _get_request(db, principal, request_id)
    if not _can_decide(principal, req):
        raise HTTPException(403, "You are not the approver for this request.")
    if req.status != RequestStatus.PENDING_APPROVAL:
        raise HTTPException(409, "Only a pending request can be approved.")

    req.status = RequestStatus.APPROVED
    req.decided_by = principal.user.id
    req.decided_at = datetime.now(timezone.utc)
    req.decision_note = payload.note

    await notify(
        db,
        org_id=principal.user.org_id,
        user_id=req.requester_id,
        type="request.approved",
        title=f"Approved: {req.title}",
        body="Approved, awaiting fulfillment.",
        link=f"/requests?id={req.id}",
    )
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="request.approved",
        object_type="request", object_id=str(req.id),
    )
    await db.commit()
    return await _serialize(db, principal, req)


@router.post("/{request_id}/reject", response_model=RequestOut)
async def reject_request(
    request_id: uuid.UUID,
    payload: RequestDecision,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> RequestOut:
    req = await _get_request(db, principal, request_id)
    if not _can_decide(principal, req):
        raise HTTPException(403, "You are not the approver for this request.")
    if req.status != RequestStatus.PENDING_APPROVAL:
        raise HTTPException(409, "Only a pending request can be rejected.")

    req.status = RequestStatus.REJECTED
    req.decided_by = principal.user.id
    req.decided_at = datetime.now(timezone.utc)
    req.decision_note = payload.note

    await notify(
        db,
        org_id=principal.user.org_id,
        user_id=req.requester_id,
        type="request.rejected",
        title=f"Rejected: {req.title}",
        body=payload.note or "Your request was not approved.",
        link=f"/requests?id={req.id}",
    )
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="request.rejected",
        object_type="request", object_id=str(req.id),
    )
    await db.commit()
    return await _serialize(db, principal, req)


@router.post("/{request_id}/fulfill", response_model=RequestOut)
async def fulfill_request(
    request_id: uuid.UUID,
    payload: RequestDecision,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> RequestOut:
    req = await _get_request(db, principal, request_id)
    if not _can_fulfill(principal, req):
        raise HTTPException(403, "You cannot fulfill this request.")

    req.status = RequestStatus.FULFILLED
    req.fulfilled_by = principal.user.id
    req.fulfilled_at = datetime.now(timezone.utc)
    req.fulfillment_note = payload.note

    await notify(
        db,
        org_id=principal.user.org_id,
        user_id=req.requester_id,
        type="request.fulfilled",
        title=f"Fulfilled: {req.title}",
        body=payload.note or "Your request has been fulfilled.",
        link=f"/requests?id={req.id}",
    )
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="request.fulfilled",
        object_type="request", object_id=str(req.id),
    )
    await db.commit()
    return await _serialize(db, principal, req)


@router.post("/{request_id}/cancel", response_model=RequestOut)
async def cancel_request(
    request_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> RequestOut:
    req = await _get_request(db, principal, request_id)
    if req.requester_id != principal.user.id and not principal.is_admin:
        raise HTTPException(403, "Only the requester can cancel this request.")
    if req.status != RequestStatus.PENDING_APPROVAL:
        raise HTTPException(409, "Only a pending request can be cancelled.")

    req.status = RequestStatus.CANCELLED
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="request.cancelled",
        object_type="request", object_id=str(req.id),
    )
    await db.commit()
    return await _serialize(db, principal, req)
