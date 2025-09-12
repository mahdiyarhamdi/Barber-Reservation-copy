"""
Email outbox dispatcher worker.
"""
from datetime import datetime, timedelta
from typing import Dict
import logging
import json

from sqlalchemy.orm import Session
from sqlalchemy import text

from app.db.models import EmailOutbox, EmailStatus, Booking
from app.services.email import send_email
from app.services.ics import make_ics
from app.core.booking_utils import format_local_time

logger = logging.getLogger(__name__)


def dispatch_due_emails(db: Session, now_utc: datetime) -> Dict[str, int]:
    """
    Process pending emails that are due for sending.
    
    Args:
        db: Database session
        now_utc: Current UTC datetime
        
    Returns:
        dict: Statistics with 'sent' and 'failed' counts
    """
    sent_count = 0
    failed_count = 0
    
    # Get pending emails that are due (with row-level locking to prevent concurrent processing)
    query = text("""
        SELECT * FROM email_outbox 
        WHERE status = 'pending' AND scheduled_at <= :now_utc 
        ORDER BY id 
        FOR UPDATE SKIP LOCKED
    """)
    
    result = db.execute(query, {"now_utc": now_utc})
    rows = result.fetchall()
    
    for row in rows:
        email_id = row.id
        try:
            # Guard: Check if this is a booking reminder and validate the booking
            if row.kind == "booking_reminder" and row.booking_id:
                booking = db.execute(
                    text("SELECT status, start_at FROM bookings WHERE id = :booking_id"),
                    {"booking_id": row.booking_id}
                ).fetchone()
                
                if not booking or booking.status != "reserved" or booking.start_at <= now_utc:
                    # Booking is invalid, cancelled, or already passed - don't send reminder
                    db.execute(
                        text("UPDATE email_outbox SET status = 'failed', last_error = 'stale_or_invalid_reminder' WHERE id = :id"),
                        {"id": email_id}
                    )
                    failed_count += 1
                    logger.warning(f"Skipped stale/invalid reminder {email_id} for booking {row.booking_id}")
                    continue
            
            # Prepare attachments for booking confirmations
            attachments = []
            if row.kind == "booking_confirm":
                # Try to extract booking info from email content or find a recent booking
                # Look for booking ID pattern in the body or subject
                booking_id = None
                try:
                    # Try to find booking in the email body (simple approach)
                    import re
                    match = re.search(r'booking.*?(\d+)', row.body.lower())
                    if match:
                        booking_id = int(match.group(1))
                except:
                    pass
                
                # If we can't find booking ID, find the most recent booking for this user
                if not booking_id:
                    recent_booking = db.execute(
                        text("SELECT id, start_at, end_at FROM bookings WHERE user_id = (SELECT id FROM users WHERE email = :email) ORDER BY created_at DESC LIMIT 1"),
                        {"email": row.to_addr}
                    ).fetchone()
                    if recent_booking:
                        booking_id = recent_booking.id
                
                # Generate ICS if we have booking info
                if booking_id:
                    booking_result = db.execute(
                        text("SELECT start_at, end_at FROM bookings WHERE id = :id"),
                        {"id": booking_id}
                    ).fetchone()
                    
                    if booking_result:
                        ics_content = make_ics(
                            uid=f"booking-{booking_id}",
                            title="Barber Appointment",
                            start_utc=booking_result.start_at,
                            end_utc=booking_result.end_at
                        )
                        attachments = [("appointment.ics", "text/calendar", ics_content)]
            
            # Send email
            send_email(
                to=row.to_addr,
                subject=row.subject,
                body=row.body,
                attachments=attachments if attachments else None
            )
            
            # Mark as sent
            db.execute(
                text("UPDATE email_outbox SET status = 'sent', sent_at = :now_utc WHERE id = :id"),
                {"now_utc": now_utc, "id": email_id}
            )
            sent_count += 1
            
            logger.info(f"Email {email_id} sent successfully to {row.to_addr}")
            
        except Exception as e:
            error_msg = str(e)[:500]  # Limit error message length
            
            # Mark as failed
            db.execute(
                text("UPDATE email_outbox SET status = 'failed', last_error = :error WHERE id = :id"),
                {"error": error_msg, "id": email_id}
            )
            failed_count += 1
            
            logger.error(f"Failed to send email {email_id}: {error_msg}")
    
    # Commit all changes
    db.commit()
    
    logger.info(f"Email dispatch completed: {sent_count} sent, {failed_count} failed")
    
    return {"sent": sent_count, "failed": failed_count}
