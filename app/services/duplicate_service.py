"""Duplicate detection service using normalized phone and normalized email."""

from typing import Optional
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session, joinedload

from app.database.models import Lead


def find_potential_duplicate_lead(
    db: Session,
    *,
    phone_normalized: str,
    email_normalized: Optional[str] = None,
    exclude_lead_id: Optional[int] = None,
) -> Optional[Lead]:
    """
    Search for an existing lead matching normalized phone or normalized email.
    Prioritizes active (non-archived) leads over archived ones.
    Never blocks or deletes records automatically so shared family phone numbers remain valid.
    """
    conditions = [Lead.phone_normalized == phone_normalized]
    if email_normalized:
        conditions.append(Lead.email_normalized == email_normalized)

    stmt = (
        select(Lead)
        .options(joinedload(Lead.course))
        .where(or_(*conditions))
        .order_by(Lead.is_archived.asc(), desc(Lead.created_at), desc(Lead.id))
    )
    if exclude_lead_id is not None:
        stmt = stmt.where(Lead.id != exclude_lead_id)

    return db.execute(stmt).scalars().first()

