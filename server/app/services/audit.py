import uuid

from sqlalchemy.orm import Session

from app.models import AuditLog


def record(db: Session, actor_id: uuid.UUID | None, action: str, target: str = "", **detail) -> None:
    """Append to audit_log. Never put phone numbers or other PII in detail."""
    db.add(AuditLog(actor_id=actor_id, action=action, target=str(target), detail=detail))
