from sqlalchemy.orm import Session

from app.models import AuditLog
from app.permissions import Actor


def record(session: Session, actor: Actor, action: str, entity: str,
           entity_id: int, **detail) -> None:
    """Write the audit row in the same transaction as the change itself."""
    session.add(AuditLog(
        org_id=actor.org_id, actor_id=actor.user_id, action=action,
        entity=entity, entity_id=entity_id, detail=detail,
    ))
