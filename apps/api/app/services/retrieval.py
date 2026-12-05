from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.document_access import document_access_filter
from app.core.permissions import Principal
from app.models.document import Document, DocumentChunk, DocumentVersion
from app.models.enums import IngestionStatus

TOP_K = 6
MAX_DISTANCE = 0.65  # cosine distance; beyond this a chunk is treated as not relevant


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    version_id: str
    document_title: str
    version_number: int
    content: str
    heading_path: str | None
    similarity: float


async def retrieve(db: AsyncSession, principal: Principal, query_embedding: list[float], top_k: int = TOP_K) -> list[RetrievedChunk]:
    """Vector search joined against the same permission predicate used everywhere else documents
    are read, so retrieval can never surface a passage the requesting user isn't allowed to see —
    the filter is part of the query, not applied afterward.
    """
    distance = DocumentChunk.embedding.cosine_distance(query_embedding)

    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            DocumentChunk.version_id,
            DocumentChunk.content,
            DocumentChunk.heading_path,
            Document.title,
            DocumentVersion.version_number,
            distance.label("distance"),
        )
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(document_access_filter(principal))
        .where(Document.current_version_id == DocumentVersion.id)
        .where(DocumentVersion.status == IngestionStatus.INDEXED)
        .order_by(distance)
        .limit(top_k)
    )

    rows = (await db.execute(stmt)).all()
    return [
        RetrievedChunk(
            chunk_id=str(row.id),
            document_id=str(row.document_id),
            version_id=str(row.version_id),
            document_title=row.title,
            version_number=row.version_number,
            content=row.content,
            heading_path=row.heading_path,
            similarity=max(0.0, 1 - row.distance),
        )
        for row in rows
        if row.distance <= MAX_DISTANCE
    ]
