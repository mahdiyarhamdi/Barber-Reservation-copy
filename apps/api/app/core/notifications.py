"""
Notification utilities for booking reminders and alerts.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.orm import Session

from app.db.models import Booking, EmailOutbox, EmailStatus, BookingStatus
from app.core.booking_utils import format_local_time, get_tehran_date


def enqueue_booking_reminder(db: Session, booking: Booking) -> Optional[EmailOutbox]:
    """
    Enqueue a 30-minute reminder email for a booking.
    
    Args:
        db: Database session
        booking: Booking object to create reminder for
        
    Returns:
        EmailOutbox entry if created, None if skipped
    """
    # Only create reminders for reserved bookings
    if booking.status != BookingStatus.reserved:
        return None
    
    # Only create reminders if user has email
    if not booking.user.email:
        return None
    
    # Calculate reminder time (30 minutes before start)
    reminder_at = booking.start_at - timedelta(minutes=30)
    
    # Create dedupe key to prevent duplicates
    dedupe_key = f"booking:{booking.id}:booking_reminder"
    
    # Check if reminder already exists (idempotent)
    existing = db.query(EmailOutbox).filter(
        EmailOutbox.dedupe_key == dedupe_key
    ).first()
    
    if existing:
        # Already exists, don't create duplicate
        return existing
    
    # Create reminder email
    tehran_date = get_tehran_date(booking.start_at)
    local_time = format_local_time(booking.start_at)
    
    reminder_email = EmailOutbox(
        to_addr=booking.user.email,
        subject="یادآوری رزرو شما",
        body=f"یادآوری: رزرو شما برای امروز {tehran_date} ساعت {local_time} است. لطفاً به موقع حاضر شوید.",
        kind="booking_reminder",
        scheduled_at=reminder_at,
        booking_id=booking.id,
        dedupe_key=dedupe_key
    )
    
    db.add(reminder_email)
    return reminder_email


def cancel_pending_reminders_for_booking(db: Session, booking_id: int, reason: str = "cancelled") -> int:
    """
    Cancel all pending reminder emails for a booking.
    
    Args:
        db: Database session
        booking_id: ID of the booking
        reason: Reason for cancellation (for last_error field)
        
    Returns:
        Number of reminders cancelled
    """
    # Find all pending reminders for this booking
    pending_reminders = db.query(EmailOutbox).filter(
        EmailOutbox.booking_id == booking_id,
        EmailOutbox.kind == "booking_reminder",
        EmailOutbox.status == EmailStatus.pending
    ).all()
    
    # Mark them as failed
    count = 0
    for reminder in pending_reminders:
        reminder.status = EmailStatus.failed
        reminder.last_error = reason
        count += 1
    
    return count


def update_reminder_recipient(db: Session, booking_id: int, new_email: str) -> int:
    """
    Update the recipient email for pending reminders of a booking.
    Used when transferring bookings to a new user.
    
    Args:
        db: Database session
        booking_id: ID of the booking
        new_email: New recipient email address
        
    Returns:
        Number of reminders updated
    """
    # Find all pending reminders for this booking
    pending_reminders = db.query(EmailOutbox).filter(
        EmailOutbox.booking_id == booking_id,
        EmailOutbox.kind == "booking_reminder",
        EmailOutbox.status == EmailStatus.pending
    ).all()
    
    # Update recipient email
    count = 0
    for reminder in pending_reminders:
        reminder.to_addr = new_email
        count += 1
    
    return count
