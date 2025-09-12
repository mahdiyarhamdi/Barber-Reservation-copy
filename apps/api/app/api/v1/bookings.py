from datetime import datetime, timezone, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from zoneinfo import ZoneInfo

from app.db.session import get_db
from app.api.deps import get_current_user, role_required
from app.db.models import User, Booking, BookingStatus, EmailOutbox, RoleEnum
from app.api.schemas import (
    BookingCreateRequest, BookingCreateResponse, BookingOut
)
from app.core.booking_utils import (
    is_valid_slot_time, is_day_locked, has_booking_same_day,
    can_user_cancel, is_slot_available, format_local_time, get_tehran_date
)
from app.core.audit import audit
from app.api.v1.waitlist import notify_waitlist_on_slot_free

router = APIRouter(prefix="/v1/bookings", tags=["bookings"])
TEHRAN_TZ = ZoneInfo("Asia/Tehran")


@router.post("", response_model=BookingCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_booking(
    request: BookingCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new booking for the current user.
    
    Rules:
    - Slot must be a valid Tuesday slot
    - Day must not be locked
    - Slot must be available
    - User can only have one booking per day
    - Only customers and admins can create bookings
    """
    # Check user role
    if current_user.role not in [RoleEnum.customer, RoleEnum.admin]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="فقط مشتریان و مدیران می‌توانند رزرو ایجاد کنند"
        )
    
    slot_start_at = request.slot_start_at
    
    # Validate slot time
    if not is_valid_slot_time(slot_start_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="زمان اسلات نامعتبر است. باید اسلات معتبر سه‌شنبه باشد."
        )
    
    # Check if day is locked
    tehran_date = get_tehran_date(slot_start_at)
    if is_day_locked(db, tehran_date):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"روز {tehran_date} قفل شده و برای رزرو در دسترس نیست"
        )
    
    # Check if user already has a booking on the same day
    if has_booking_same_day(db, current_user.id, tehran_date):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="شما قبلاً برای این روز رزرو دارید. در هر روز فقط یک رزرو مجاز است."
        )
    
    # Calculate end time (30 minutes later)
    slot_end_at = slot_start_at + timedelta(minutes=30)
    
    try:
        # Create booking within transaction
        booking = Booking(
            user_id=current_user.id,
            start_at=slot_start_at,
            end_at=slot_end_at,
            status=BookingStatus.reserved,
            created_at=datetime.now(timezone.utc)
        )
        
        db.add(booking)
        db.flush()  # Get the ID without committing
        
        # Create email outbox entry for confirmation
        email_entry = EmailOutbox(
            to_addr=current_user.email,
            subject="رزرو شما ثبت شد",
            body=f"Your booking #{booking.id} for {format_local_time(slot_start_at)} on {tehran_date} has been confirmed.",
            kind="booking_confirm",
            scheduled_at=datetime.now(timezone.utc)
        )
        db.add(email_entry)
        
        # Audit log
        audit(
            db=db,
            action="create_booking",
            actor_user_id=current_user.id,
            booking_id=booking.id,
            meta={
                "slot_start_at": slot_start_at.isoformat(),
                "tehran_date": str(tehran_date)
            }
        )
        
        # Enqueue 30-minute reminder
        from app.core.notifications import enqueue_booking_reminder
        enqueue_booking_reminder(db, booking)
        
        db.commit()
        db.refresh(booking)
        
        return BookingCreateResponse(
            id=booking.id,
            start_at=booking.start_at,
            end_at=booking.end_at,
            status=booking.status
        )
        
    except IntegrityError:
        db.rollback()
        # Check if it's a duplicate start_at constraint
        if is_slot_available(db, slot_start_at):
            # Some other integrity constraint failed
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ایجاد رزرو به دلیل محدودیت‌های داده‌ای ناموفق بود"
            )
        else:
            # Slot is already booked
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="این اسلات قبلاً رزرو شده است"
            )


@router.get("/me", response_model=List[BookingOut])
async def get_my_bookings(
    from_date: Optional[str] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="End date filter (YYYY-MM-DD)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get current user's bookings with optional date filtering.
    """
    query = db.query(Booking).filter(Booking.user_id == current_user.id)
    
    # Apply date filters if provided
    if from_date:
        try:
            from_dt = datetime.strptime(from_date, "%Y-%m-%d")
            from_utc = datetime.combine(from_dt.date(), datetime.min.time(), tzinfo=TEHRAN_TZ).astimezone(timezone.utc)
            query = query.filter(Booking.start_at >= from_utc)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid from_date format. Use YYYY-MM-DD"
            )
    
    if to_date:
        try:
            to_dt = datetime.strptime(to_date, "%Y-%m-%d")
            to_utc = datetime.combine(to_dt.date(), datetime.max.time(), tzinfo=TEHRAN_TZ).astimezone(timezone.utc)
            query = query.filter(Booking.start_at <= to_utc)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid to_date format. Use YYYY-MM-DD"
            )
    
    bookings = query.order_by(Booking.start_at).all()
    
    # Convert to response format
    result = []
    for booking in bookings:
        booking_out = BookingOut(
            id=booking.id,
            start_at=booking.start_at,
            end_at=booking.end_at,
            start_at_local=format_local_time(booking.start_at),
            end_at_local=format_local_time(booking.end_at),
            status=booking.status,
            created_at=booking.created_at,
            cancelled_at=booking.cancelled_at,
            cancelled_by=booking.cancelled_by
        )
        result.append(booking_out)
    
    return result


@router.delete("/{booking_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Cancel a booking.
    
    Rules:
    - User can only cancel their own bookings
    - Admin can cancel any booking
    - User must cancel at least 60 minutes before start time
    - Admin can cancel anytime
    """
    # Get the booking
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="رزرو یافت نشد"
        )
    
    # Check if booking is already cancelled
    if booking.status == BookingStatus.cancelled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رزرو قبلاً لغو شده است"
        )
    
    # Check permissions
    is_admin = current_user.role == RoleEnum.admin
    is_owner = booking.user_id == current_user.id
    
    if not (is_owner or is_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="شما فقط می‌توانید رزروهای خودتان را لغو کنید"
        )
    
    # Check cancellation deadline for non-admin users
    if not is_admin and not can_user_cancel(booking):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رزروها فقط حداقل ۶۰ دقیقه قبل از شروع قابل لغو هستند"
        )
    
    try:
        # Update booking status
        booking.status = BookingStatus.cancelled
        booking.cancelled_at = datetime.now(timezone.utc)
        booking.cancelled_by = "admin" if is_admin else "user"
        
        # Create email outbox entry for cancellation notification
        user = db.query(User).filter(User.id == booking.user_id).first()
        if user and user.email:
            email_entry = EmailOutbox(
                to_addr=user.email,
                subject="رزرو شما لغو شد",
                body=f"Your booking #{booking.id} for {format_local_time(booking.start_at)} on {get_tehran_date(booking.start_at)} has been cancelled.",
                kind="booking_cancel",
                scheduled_at=datetime.now(timezone.utc)
            )
            db.add(email_entry)
        
        # Cancel pending reminders for this booking
        from app.core.notifications import cancel_pending_reminders_for_booking
        cancel_pending_reminders_for_booking(db, booking.id, "cancelled")
        
        # Audit log
        action = "cancel_by_admin" if is_admin else "cancel_by_user"
        audit(
            db=db,
            action=action,
            actor_user_id=current_user.id,
            booking_id=booking.id,
            meta={
                "cancelled_at": booking.cancelled_at.isoformat(),
                "original_start_at": booking.start_at.isoformat()
            }
        )
        
        # Notify waitlist users that slot is now available
        try:
            notify_waitlist_on_slot_free(db, booking.start_at)
        except Exception as e:
            # Log error but don't fail the cancellation
            print(f"Waitlist notification failed: {e}")
        
        db.commit()
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel booking"
        )
