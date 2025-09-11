from datetime import datetime, date, timedelta, timezone
from typing import List, Optional, NamedTuple
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from app.db.models import DayLock, Booking

# Constants
SLOT_MINUTES = 30
TZ_TEHRAN = "Asia/Tehran"
MORNING_START = "09:30"
MORNING_END = "12:00"
AFTERNOON_START = "13:00" 
AFTERNOON_END = "18:00"


class Slot(NamedTuple):
    """Internal slot representation with UTC times."""
    start_at_utc: datetime
    end_at_utc: datetime


class SlotOut(NamedTuple):
    """Output slot with availability info."""
    start_at_utc: datetime
    end_at_utc: datetime
    start_at_local: str
    end_at_local: str
    available: bool
    reason: Optional[str] = None


def parse_target_tuesday(date_str: Optional[str] = None) -> date:
    """
    Parse target Tuesday date.
    
    Args:
        date_str: Optional date string in YYYY-MM-DD format
        
    Returns:
        date: Target Tuesday date
        
    Raises:
        ValueError: If date_str is not a Tuesday
    """
    tehran_tz = ZoneInfo(TZ_TEHRAN)
    
    if date_str is None:
        # Find next Tuesday relative to today in Tehran timezone
        today = datetime.now(tehran_tz).date()
        days_until_tuesday = (1 - today.weekday()) % 7  # Tuesday is weekday 1
        if days_until_tuesday == 0:
            # Today is Tuesday, get next Tuesday
            days_until_tuesday = 7
        target_date = today + timedelta(days=days_until_tuesday)
        return target_date
    
    # Parse provided date
    try:
        target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"Invalid date format: {date_str}. Expected YYYY-MM-DD")
    
    # Check if it's a Tuesday (weekday 1)
    if target_date.weekday() != 1:
        raise ValueError(f"Date {date_str} is not a Tuesday")
    
    return target_date


def build_slots_for_tuesday(tuesday_date: date) -> List[Slot]:
    """
    Build 30-minute slots for a Tuesday.
    
    Morning: 09:30-12:00 (5 slots)
    Afternoon: 13:00-18:00 (10 slots) 
    Total: 15 slots
    
    Args:
        tuesday_date: The Tuesday date to generate slots for
        
    Returns:
        List[Slot]: List of slots with UTC times
    """
    tehran_tz = ZoneInfo(TZ_TEHRAN)
    slots = []
    
    # Morning slots: 09:30, 10:00, 10:30, 11:00, 11:30
    morning_start = datetime.strptime(MORNING_START, "%H:%M").time()
    morning_end = datetime.strptime(MORNING_END, "%H:%M").time()
    
    current_time = datetime.combine(tuesday_date, morning_start, tzinfo=tehran_tz)
    end_time = datetime.combine(tuesday_date, morning_end, tzinfo=tehran_tz)
    
    while current_time < end_time:
        slot_end = current_time + timedelta(minutes=SLOT_MINUTES)
        slots.append(Slot(
            start_at_utc=current_time.astimezone(timezone.utc),
            end_at_utc=slot_end.astimezone(timezone.utc)
        ))
        current_time += timedelta(minutes=SLOT_MINUTES)
    
    # Afternoon slots: 13:00, 13:30, ..., 17:30
    afternoon_start = datetime.strptime(AFTERNOON_START, "%H:%M").time()
    afternoon_end = datetime.strptime(AFTERNOON_END, "%H:%M").time()
    
    current_time = datetime.combine(tuesday_date, afternoon_start, tzinfo=tehran_tz)
    end_time = datetime.combine(tuesday_date, afternoon_end, tzinfo=tehran_tz)
    
    while current_time < end_time:
        slot_end = current_time + timedelta(minutes=SLOT_MINUTES)
        slots.append(Slot(
            start_at_utc=current_time.astimezone(timezone.utc),
            end_at_utc=slot_end.astimezone(timezone.utc)
        ))
        current_time += timedelta(minutes=SLOT_MINUTES)
    
    return slots


def annotate_availability(slots: List[Slot], db: Session, tuesday_date: date) -> List[SlotOut]:
    """
    Annotate slots with availability information.
    
    Args:
        slots: List of raw slots
        db: Database session
        tuesday_date: The Tuesday date being queried
        
    Returns:
        List[SlotOut]: Slots with availability info
    """
    tehran_tz = ZoneInfo(TZ_TEHRAN)
    
    # Check if day is locked
    day_lock = db.query(DayLock).filter(DayLock.day == tuesday_date).first()
    is_day_locked = day_lock is not None
    
    # Get all bookings for this day
    day_start_tehran = datetime.combine(tuesday_date, datetime.min.time(), tzinfo=tehran_tz)
    day_end_tehran = datetime.combine(tuesday_date, datetime.max.time(), tzinfo=tehran_tz)
    day_start_utc = day_start_tehran.astimezone(timezone.utc)
    day_end_utc = day_end_tehran.astimezone(timezone.utc)
    
    bookings = db.query(Booking).filter(
        Booking.start_at >= day_start_utc,
        Booking.start_at <= day_end_utc,
        Booking.status.in_(['reserved', 'done'])
    ).all()
    
    # Create a set of booked start times for fast lookup
    booked_times = {booking.start_at for booking in bookings}
    
    # Annotate each slot
    result = []
    for slot in slots:
        if is_day_locked:
            slot_out = SlotOut(
                start_at_utc=slot.start_at_utc,
                end_at_utc=slot.end_at_utc,
                start_at_local=slot.start_at_utc.astimezone(tehran_tz).strftime("%H:%M"),
                end_at_local=slot.end_at_utc.astimezone(tehran_tz).strftime("%H:%M"),
                available=False,
                reason="locked"
            )
        elif slot.start_at_utc in booked_times:
            slot_out = SlotOut(
                start_at_utc=slot.start_at_utc,
                end_at_utc=slot.end_at_utc,
                start_at_local=slot.start_at_utc.astimezone(tehran_tz).strftime("%H:%M"),
                end_at_local=slot.end_at_utc.astimezone(tehran_tz).strftime("%H:%M"),
                available=False,
                reason="booked"
            )
        else:
            slot_out = SlotOut(
                start_at_utc=slot.start_at_utc,
                end_at_utc=slot.end_at_utc,
                start_at_local=slot.start_at_utc.astimezone(tehran_tz).strftime("%H:%M"),
                end_at_local=slot.end_at_utc.astimezone(tehran_tz).strftime("%H:%M"),
                available=True,
                reason=None
            )
        result.append(slot_out)
    
    return result
