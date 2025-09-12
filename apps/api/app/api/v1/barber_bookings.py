from datetime import datetime, timezone, date, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo

from app.db.session import get_db
from app.api.deps import get_current_user, role_required
from app.db.models import User, Booking, BookingStatus, RoleEnum
from app.api.schemas import BookingOut
from app.core.booking_utils import format_local_time
from app.core.audit import audit

router = APIRouter(prefix="/v1/barber", tags=["barber"])
TEHRAN_TZ = ZoneInfo("Asia/Tehran")


class BarberBookingOut(BookingOut):
    """Extended booking info for barbers including user details."""
    user_name: str
    user_email: Optional[str] = None


@router.get("/bookings", response_model=List[BarberBookingOut])
async def get_barber_bookings(
    week: Optional[str] = Query(None, description="Week in YYYY-Www format (e.g., 2025-W37)"),
    from_date: Optional[str] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="End date filter (YYYY-MM-DD)"),
    current_user: User = Depends(role_required([RoleEnum.barber])),
    db: Session = Depends(get_db)
):
    """
    Get bookings for barber view with user information.
    
    Can filter by week (YYYY-Www format) or date range.
    """
    query = db.query(Booking).join(User, Booking.user_id == User.id)
    
    # Apply week filter if provided
    if week:
        try:
            # Parse week format YYYY-Www
            year, week_num = week.split('-W')
            year = int(year)
            week_num = int(week_num)
            
            # Calculate start of week (Monday) in Tehran timezone
            jan1 = date(year, 1, 1)
            # Find first Monday of the year
            first_monday = jan1 + timedelta(days=(7 - jan1.weekday()) % 7)
            if jan1.weekday() == 0:  # If Jan 1 is Monday
                first_monday = jan1
            
            week_start = first_monday + timedelta(weeks=week_num - 1)
            week_end = week_start + timedelta(days=6)
            
            # Convert to UTC range
            week_start_tehran = datetime.combine(week_start, datetime.min.time(), tzinfo=TEHRAN_TZ)
            week_end_tehran = datetime.combine(week_end, datetime.max.time(), tzinfo=TEHRAN_TZ)
            week_start_utc = week_start_tehran.astimezone(timezone.utc)
            week_end_utc = week_end_tehran.astimezone(timezone.utc)
            
            query = query.filter(
                Booking.start_at >= week_start_utc,
                Booking.start_at <= week_end_utc
            )
            
        except (ValueError, IndexError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid week format. Use YYYY-Www (e.g., 2025-W37)"
            )
    
    # Apply date filters if provided (and no week filter)
    elif from_date or to_date:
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
    
    # Default to current week if no filters provided
    else:
        today = datetime.now(TEHRAN_TZ).date()
        # Find Monday of current week
        days_since_monday = today.weekday()
        week_start = today - timedelta(days=days_since_monday)
        week_end = week_start + timedelta(days=6)
        
        week_start_tehran = datetime.combine(week_start, datetime.min.time(), tzinfo=TEHRAN_TZ)
        week_end_tehran = datetime.combine(week_end, datetime.max.time(), tzinfo=TEHRAN_TZ)
        week_start_utc = week_start_tehran.astimezone(timezone.utc)
        week_end_utc = week_end_tehran.astimezone(timezone.utc)
        
        query = query.filter(
            Booking.start_at >= week_start_utc,
            Booking.start_at <= week_end_utc
        )
    
    bookings = query.order_by(Booking.start_at).all()
    
    # Convert to response format with user info
    result = []
    for booking in bookings:
        user = db.query(User).filter(User.id == booking.user_id).first()
        
        booking_out = BarberBookingOut(
            id=booking.id,
            start_at=booking.start_at,
            end_at=booking.end_at,
            start_at_local=format_local_time(booking.start_at),
            end_at_local=format_local_time(booking.end_at),
            status=booking.status,
            created_at=booking.created_at,
            cancelled_at=booking.cancelled_at,
            cancelled_by=booking.cancelled_by,
            user_name=user.name or user.username if user else "Unknown",
            user_email=user.email if user else None
        )
        result.append(booking_out)
    
    return result


@router.post("/bookings/{booking_id}:done", status_code=status.HTTP_204_NO_CONTENT)
async def mark_booking_done(
    booking_id: int,
    current_user: User = Depends(role_required([RoleEnum.barber])),
    db: Session = Depends(get_db)
):
    """
    Mark a booking as completed/done.
    
    Only barbers can mark bookings as done.
    """
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found"
        )
    
    # Check if booking is in a valid state to be marked as done
    if booking.status not in [BookingStatus.reserved]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only reserved bookings can be marked as done"
        )
    
    try:
        # Update booking status
        booking.status = BookingStatus.done
        
        # Audit log
        audit(
            db=db,
            action="mark_done",
            actor_user_id=current_user.id,
            booking_id=booking.id,
            meta={
                "marked_at": datetime.now(timezone.utc).isoformat(),
                "booking_start_at": booking.start_at.isoformat()
            }
        )
        
        db.commit()
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to mark booking as done"
        )


@router.post("/bookings/{booking_id}:no_show", status_code=status.HTTP_204_NO_CONTENT)
async def mark_booking_no_show(
    booking_id: int,
    current_user: User = Depends(role_required([RoleEnum.barber])),
    db: Session = Depends(get_db)
):
    """
    Mark a booking as no-show.
    
    This is purely a reporting label - no penalties are applied.
    Only barbers can mark bookings as no-show.
    """
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found"
        )
    
    # Check if booking is in a valid state to be marked as no-show
    if booking.status not in [BookingStatus.reserved]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only reserved bookings can be marked as no-show"
        )
    
    try:
        # Update booking status
        booking.status = BookingStatus.no_show
        
        # Audit log
        audit(
            db=db,
            action="mark_no_show",
            actor_user_id=current_user.id,
            booking_id=booking.id,
            meta={
                "marked_at": datetime.now(timezone.utc).isoformat(),
                "booking_start_at": booking.start_at.isoformat()
            }
        )
        
        db.commit()
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to mark booking as no-show"
        )
