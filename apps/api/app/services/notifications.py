import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


async def notify(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    type: str,
    title: str,
    body: str = "",
    link: str | None = None,
) -> None:
    db.add(Notification(org_id=org_id, user_id=user_id, type=type, title=title, body=body, link=link))
    await db.flush()
