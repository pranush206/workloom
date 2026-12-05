"""Authorization predicate applied to every document query — retrieval, listing, download, and
citation resolution all go through this so a permission check can never be skipped or applied only
after the fact. See docs/adr/001-retrieval-pipeline.md.
"""

from sqlalchemy import or_
from sqlalchemy.sql import ColumnElement

from app.core.permissions import Principal
from app.models.document import Document
from app.models.enums import Visibility


def document_access_filter(principal: Principal) -> ColumnElement:
    if principal.is_admin:
        return Document.is_deleted.is_(False)

    clauses = [
        Document.visibility == Visibility.ORG,
        Document.owner_id == principal.user.id,
    ]
    if principal.member_department_ids:
        clauses.append(
            (Document.visibility == Visibility.DEPARTMENT)
            & Document.department_id.in_(principal.member_department_ids)
        )
    return Document.is_deleted.is_(False) & or_(*clauses)
