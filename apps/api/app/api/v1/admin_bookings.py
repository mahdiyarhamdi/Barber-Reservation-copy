from datetime import datetime, timezone, date
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from zoneinfo import ZoneInfo

from app.db.session import get_db
from app.api.deps import get_current_user, role_required
from app.db.models import User, Booking, DayLock, BookingStatus, EmailOutbox, RoleEnum
from app.api.schemas import (
    DayLockCreateRequest, DayLockCreateResponse,
    BookingTransferRequest, BookingTransferResponse
)
from app.core.booking_utils import get_tehran_date
from app.core.audit import audit
from app.api.v1.waitlist import notify_waitlist_on_slot_free

router = APIRouter(prefix="/v1/admin", tags=["admin"])
TEHRAN_TZ = ZoneInfo("Asia/Tehran")


@router.post("/day-locks", response_model=DayLockCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_day_lock(
    request: DayLockCreateRequest,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Create a day lock and cancel all bookings for that day.
    
    Only admins can create day locks.
    """
    try:
        # Parse the date
        target_date = datetime.strptime(request.day, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid date format. Use YYYY-MM-DD"
        )
    
    try:
        # Create the day lock
        day_lock = DayLock(
            day=target_date,
            reason=request.reason,
            locked_by=current_user.id
        )
        
        db.add(day_lock)
        db.flush()  # Get the ID without committing
        
        # Find all bookings for this day in Tehran timezone
        day_start_tehran = datetime.combine(target_date, datetime.min.time(), tzinfo=TEHRAN_TZ)
        day_end_tehran = datetime.combine(target_date, datetime.max.time(), tzinfo=TEHRAN_TZ)
        day_start_utc = day_start_tehran.astimezone(timezone.utc)
        day_end_utc = day_end_tehran.astimezone(timezone.utc)
        
        affected_bookings = db.query(Booking).filter(
            Booking.start_at >= day_start_utc,
            Booking.start_at <= day_end_utc,
            Booking.status.in_([BookingStatus.reserved, BookingStatus.done])
        ).all()
        
        cancelled_count = 0
        cancelled_slots = []  # Track slots for waitlist notification
        
        for booking in affected_bookings:
            # Cancel the booking
            booking.status = BookingStatus.cancelled
            booking.cancelled_at = datetime.now(timezone.utc)
            booking.cancelled_by = "admin"
            
            # Create email notification
            user = db.query(User).filter(User.id == booking.user_id).first()
            if user and user.email:
                email_entry = EmailOutbox(
                    to_addr=user.email,
                    subject="Booking Cancelled - Day Locked",
                    body=f"Your booking for {booking.start_at.strftime('%Y-%m-%d %H:%M')} UTC has been cancelled due to: {request.reason}",
                    kind="admin_day_lock_cancel",
                    scheduled_at=datetime.now(timezone.utc)
                )
                db.add(email_entry)
            
            cancelled_slots.append(booking.start_at)
            cancelled_count += 1
            
            # Cancel pending reminders for this booking
            from app.core.notifications import cancel_pending_reminders_for_booking
            cancel_pending_reminders_for_booking(db, booking.id, "day_locked")
        
        # Audit log
        audit(
            db=db,
            action="day_lock_create",
            actor_user_id=current_user.id,
            meta={
                "day": str(target_date),
                "reason": request.reason,
                "affected_bookings": cancelled_count,
                "day_lock_id": day_lock.id
            }
        )
        
        # Notify waitlist users for each cancelled slot
        for slot_start_at in cancelled_slots:
            notify_waitlist_on_slot_free(db, slot_start_at)
        
        db.commit()
        db.refresh(day_lock)
        
        return DayLockCreateResponse(
            id=day_lock.id,
            day=str(day_lock.day),
            reason=day_lock.reason,
            cancelled_count=cancelled_count
        )
        
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Day lock already exists for {request.day}"
        )


@router.delete("/day-locks/{day_lock_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_day_lock(
    day_lock_id: int,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Remove a day lock. 
    
    Note: This does not restore previously cancelled bookings.
    """
    day_lock = db.query(DayLock).filter(DayLock.id == day_lock_id).first()
    if not day_lock:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Day lock not found"
        )
    
    # Audit log
    audit(
        db=db,
        action="day_lock_remove",
        actor_user_id=current_user.id,
        meta={
            "day": str(day_lock.day),
            "reason": day_lock.reason,
            "day_lock_id": day_lock.id
        }
    )
    
    db.delete(day_lock)
    db.commit()


@router.post("/bookings/{booking_id}:transfer", response_model=BookingTransferResponse)
async def transfer_booking(
    booking_id: int,
    request: BookingTransferRequest,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Transfer a booking to another user.
    
    Only admins can transfer bookings.
    The booking must be in the future and in 'reserved' status.
    """
    # Get the booking
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found"
        )
    
    # Check booking status
    if booking.status != BookingStatus.reserved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only reserved bookings can be transferred"
        )
    
    # Check if booking is in the future
    if booking.start_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot transfer bookings that have already started or passed"
        )
    
    # Get the new user
    new_user = db.query(User).filter(User.id == request.new_user_id).first()
    if not new_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found"
        )
    
    # Check if new user already has a booking on the same day
    tehran_date = get_tehran_date(booking.start_at)
    day_start_tehran = datetime.combine(tehran_date, datetime.min.time(), tzinfo=TEHRAN_TZ)
    day_end_tehran = datetime.combine(tehran_date, datetime.max.time(), tzinfo=TEHRAN_TZ)
    day_start_utc = day_start_tehran.astimezone(timezone.utc)
    day_end_utc = day_end_tehran.astimezone(timezone.utc)
    
    existing_booking = db.query(Booking).filter(
        Booking.user_id == request.new_user_id,
        Booking.start_at >= day_start_utc,
        Booking.start_at <= day_end_utc,
        Booking.status.in_([BookingStatus.reserved, BookingStatus.done]),
        Booking.id != booking_id  # Exclude current booking
    ).first()
    
    if existing_booking:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Target user already has a booking on this day"
        )
    
    try:
        # Store old user info for response
        old_user_id = booking.user_id
        old_user = db.query(User).filter(User.id == old_user_id).first()
        
        # Transfer the booking
        booking.user_id = request.new_user_id
        
        # Create email notifications
        if old_user and old_user.email:
            email_entry = EmailOutbox(
                to_addr=old_user.email,
                subject="Booking Transferred",
                body=f"Your booking for {booking.start_at.strftime('%Y-%m-%d %H:%M')} UTC has been transferred to another user. Reason: {request.reason}",
                kind="transfer_old_user",
                scheduled_at=datetime.now(timezone.utc)
            )
            db.add(email_entry)
        
        if new_user.email:
            email_entry = EmailOutbox(
                to_addr=new_user.email,
                subject="Booking Transferred to You",
                body=f"A booking for {booking.start_at.strftime('%Y-%m-%d %H:%M')} UTC has been transferred to you. Reason: {request.reason}",
                kind="transfer_new_user",
                scheduled_at=datetime.now(timezone.utc)
            )
            db.add(email_entry)
        
        # Update reminder recipient for pending reminders
        from app.core.notifications import update_reminder_recipient, enqueue_booking_reminder
        if new_user.email:
            update_reminder_recipient(db, booking.id, new_user.email)
            # Also ensure there's a reminder for the new user (in case there wasn't one)
            enqueue_booking_reminder(db, booking)
        
        # Audit log
        audit(
            db=db,
            action="transfer_booking",
            actor_user_id=current_user.id,
            booking_id=booking.id,
            meta={
                "old_user_id": old_user_id,
                "new_user_id": request.new_user_id,
                "reason": request.reason,
                "booking_start_at": booking.start_at.isoformat()
            }
        )
        
        db.commit()
        
        return BookingTransferResponse(
            id=booking.id,
            old_user_id=old_user_id,
            new_user_id=request.new_user_id,
            reason=request.reason
        )
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to transfer booking"
        )
