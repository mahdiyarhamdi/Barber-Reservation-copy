"""
Internal API endpoints for administrative tasks.
"""
from datetime import datetime, timezone, timedelta, date
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Dict, Optional
from pydantic import BaseModel

from app.db.session import get_db
from app.api.deps import role_required
from app.db.models import RoleEnum, Booking, BookingStatus, EmailOutbox
from app.workers.dispatch import dispatch_due_emails

router = APIRouter(prefix="/v1/internal", tags=["internal"])


class ReconcileRequest(BaseModel):
    """Request model for reconcile reminders endpoint."""
    from_date: Optional[str] = None  # YYYY-MM-DD format
    to_date: Optional[str] = None    # YYYY-MM-DD format


@router.post("/dispatch-emails", response_model=Dict[str, int])
async def dispatch_emails(
    current_user = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Manually trigger email dispatch for pending outbox emails.
    
    Only accessible by admin users.
    
    Returns:
        dict: Statistics with 'sent' and 'failed' counts
    """
    now_utc = datetime.now(timezone.utc)
    stats = dispatch_due_emails(db, now_utc)
    return stats


@router.post("/reconcile-reminders", response_model=Dict[str, int])
async def reconcile_reminders(
    request: ReconcileRequest = ReconcileRequest(),
    current_user = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Reconcile booking reminders by creating missing reminder emails.
    
    Finds all reserved bookings in the specified date range (or next 30 days by default)
    and ensures they have reminder emails scheduled.
    
    Only accessible by admin users.
    
    Args:
        request: Optional date range filter
        
    Returns:
        dict: Statistics with 'created' and 'skipped' counts
    """
    from app.core.notifications import enqueue_booking_reminder
    
    # Determine date range
    now_utc = datetime.now(timezone.utc)
    
    if request.from_date:
        try:
            from_dt = datetime.strptime(request.from_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid from_date format. Use YYYY-MM-DD"
            )
    else:
        from_dt = now_utc
    
    if request.to_date:
        try:
            to_dt = datetime.strptime(request.to_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            # Set to end of day
            to_dt = to_dt.replace(hour=23, minute=59, second=59)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid to_date format. Use YYYY-MM-DD"
            )
    else:
        # Default to 30 days from now
        to_dt = now_utc + timedelta(days=30)
    
    # Find all reserved bookings in the date range
    bookings = db.query(Booking).filter(
        Booking.status == BookingStatus.reserved,
        Booking.start_at >= from_dt,
        Booking.start_at <= to_dt
    ).all()
    
    created_count = 0
    skipped_count = 0
    
    for booking in bookings:
        # Check if reminder already exists before creating
        dedupe_key = f"booking:{booking.id}:booking_reminder"
        existing = db.query(EmailOutbox).filter(
            EmailOutbox.dedupe_key == dedupe_key
        ).first()
        
        if existing:
            skipped_count += 1
        else:
            # Create new reminder
            reminder = enqueue_booking_reminder(db, booking)
            if reminder:
                created_count += 1
            else:
                skipped_count += 1
    
    # Commit all changes
    db.commit()
    
    return {
        "created": created_count,
        "skipped": skipped_count
    }
