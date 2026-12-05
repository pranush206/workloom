import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent


async def record_event(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    action: str,
    object_type: str,
    object_id: str | None = None,
    outcome: str = "success",
    metadata: dict | None = None,
) -> None:
    event = AuditEvent(
        org_id=org_id,
        actor_user_id=actor_user_id,
        action=action,
        object_type=object_type,
        object_id=object_id,
        outcome=outcome,
        event_metadata=metadata or {},
    )
    db.add(event)
    await db.flush()
