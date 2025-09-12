from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db.session import get_db
from app.api.deps import get_current_user
from app.db.models import User, Booking, Waitlist, BookingStatus, EmailOutbox
from app.api.schemas import WaitlistCreateRequest, WaitlistCreateResponse
from app.core.booking_utils import is_valid_slot_time, is_slot_available
from app.core.audit import audit

router = APIRouter(prefix="/v1/waitlist", tags=["waitlist"])


@router.post("", response_model=WaitlistCreateResponse, status_code=status.HTTP_201_CREATED)
async def join_waitlist(
    request: WaitlistCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Join waitlist for a slot.
    
    Rules:
    - Slot must be a valid Tuesday slot
    - Slot must currently be booked (not available)
    - If slot is available, user should book directly instead
    - Idempotent: if already in waitlist, return existing entry
    """
    slot_start_at = request.slot_start_at
    
    # Validate slot time
    if not is_valid_slot_time(slot_start_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="زمان اسلات نامعتبر است. باید اسلات معتبر سه‌شنبه باشد."
        )
    
    # Check if slot is available - if so, user should book directly
    if is_slot_available(db, slot_start_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="این اسلات در حال حاضر در دسترس است. لطفاً مستقیماً رزرو کنید به جای اضافه شدن به لیست انتظار."
        )
    
    # Check if user is already in waitlist for this slot (idempotent)
    existing_waitlist = db.query(Waitlist).filter(
        Waitlist.user_id == current_user.id,
        Waitlist.slot_start_at == slot_start_at
    ).first()
    
    if existing_waitlist:
        # Return existing entry with 200 status
        return WaitlistCreateResponse(
            id=existing_waitlist.id,
            slot_start_at=existing_waitlist.slot_start_at,
            created_at=existing_waitlist.created_at
        )
    
    try:
        # Create waitlist entry
        waitlist_entry = Waitlist(
            user_id=current_user.id,
            slot_start_at=slot_start_at,
            created_at=datetime.now(timezone.utc)
        )
        
        db.add(waitlist_entry)
        db.flush()  # Get the ID without committing
        
        # Audit log
        audit(
            db=db,
            action="join_waitlist",
            actor_user_id=current_user.id,
            meta={
                "slot_start_at": slot_start_at.isoformat(),
                "waitlist_id": waitlist_entry.id
            }
        )
        
        db.commit()
        db.refresh(waitlist_entry)
        
        return WaitlistCreateResponse(
            id=waitlist_entry.id,
            slot_start_at=waitlist_entry.slot_start_at,
            created_at=waitlist_entry.created_at
        )
        
    except IntegrityError:
        db.rollback()
        # This might happen in rare race conditions
        # Try to get the existing entry again
        existing = db.query(Waitlist).filter(
            Waitlist.user_id == current_user.id,
            Waitlist.slot_start_at == slot_start_at
        ).first()
        
        if existing:
            return WaitlistCreateResponse(
                id=existing.id,
                slot_start_at=existing.slot_start_at,
                created_at=existing.created_at
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to join waitlist"
            )


def notify_waitlist_on_slot_free(db: Session, slot_start_at: datetime) -> int:
    """
    Create notification queue entries for all users in waitlist when a slot becomes free.
    
    This function should be called whenever a booking is cancelled or a day is locked.
    
    Args:
        db: Database session
        slot_start_at: The slot that became available
        
    Returns:
        int: Number of waitlist entries notified
    """
    # Get all waitlist entries for this slot
    waitlist_entries = db.query(Waitlist).filter(
        Waitlist.slot_start_at == slot_start_at
    ).all()
    
    if not waitlist_entries:
        return 0
    
    # Create email outbox entries for all waitlisted users
    notification_count = 0
    for entry in waitlist_entries:
        user = db.query(User).filter(User.id == entry.user_id).first()
        if user and user.email:
            email_entry = EmailOutbox(
                to_addr=user.email,
                subject="Slot Available - Act Fast!",
                body=f"A slot you were waiting for is now available: {slot_start_at.strftime('%Y-%m-%d %H:%M')} UTC. Book it quickly before someone else does!",
                kind="waitlist_notify",
                scheduled_at=datetime.now(timezone.utc)
            )
            db.add(email_entry)
            notification_count += 1
    
    # Log the notification dispatch
    audit(
        db=db,
        action="waitlist_notify_dispatch_queued",
        meta={
            "slot_start_at": slot_start_at.isoformat(),
            "count": notification_count
        }
    )
    
    return notification_count
