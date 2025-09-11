from sqlalchemy.orm import Session
from typing import Optional, Dict, Any

from app.db.models import AuditLog


def audit(
    db: Session, 
    action: str, 
    actor_user_id: Optional[int] = None, 
    booking_id: Optional[int] = None, 
    meta: Optional[Dict[str, Any]] = None
) -> None:
    """Log audit event to database.
    
    Args:
        db: Database session
        action: Action performed (e.g., 'login_success', 'login_failed', 'booking_created')
        actor_user_id: ID of user performing the action
        booking_id: ID of related booking (if applicable)
        meta: Additional metadata as JSON
    """
    audit_log = AuditLog(
        action=action,
        actor_user_id=actor_user_id,
        booking_id=booking_id,
        meta=meta
    )
    db.add(audit_log)
    db.commit()
