from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel

from app.db.models import BookingStatus


class SlotOut(BaseModel):
    """Output slot with availability information."""
    start_at_utc: datetime
    end_at_utc: datetime
    start_at_local: str  # HH:MM format in Tehran timezone
    end_at_local: str    # HH:MM format in Tehran timezone
    available: bool
    reason: Optional[str] = None


class SlotsResponse(BaseModel):
    """Response for slots endpoint."""
    date_local: str  # YYYY-MM-DD format
    timezone: str = "Asia/Tehran"
    total: int
    available: int
    slots: List[SlotOut]


# Booking schemas
class BookingCreateRequest(BaseModel):
    """Request to create a booking."""
    slot_start_at: datetime  # UTC datetime


class BookingOut(BaseModel):
    """Output booking information."""
    id: int
    start_at: datetime  # UTC
    end_at: datetime    # UTC
    start_at_local: str  # HH:MM format in Tehran timezone
    end_at_local: str    # HH:MM format in Tehran timezone
    status: BookingStatus
    created_at: datetime
    cancelled_at: Optional[datetime] = None
    cancelled_by: Optional[str] = None
    
    model_config = {"from_attributes": True}


class BookingCreateResponse(BaseModel):
    """Response after creating a booking."""
    id: int
    start_at: datetime
    end_at: datetime
    status: BookingStatus


# Waitlist schemas
class WaitlistCreateRequest(BaseModel):
    """Request to join waitlist."""
    slot_start_at: datetime  # UTC datetime


class WaitlistCreateResponse(BaseModel):
    """Response after joining waitlist."""
    id: int
    slot_start_at: datetime
    created_at: datetime


# Admin schemas
class DayLockCreateRequest(BaseModel):
    """Request to create a day lock."""
    day: str  # YYYY-MM-DD format
    reason: str


class DayLockCreateResponse(BaseModel):
    """Response after creating day lock."""
    id: int
    day: str
    reason: str
    cancelled_count: int


class BookingTransferRequest(BaseModel):
    """Request to transfer a booking."""
    new_user_id: int
    reason: str


class BookingTransferResponse(BaseModel):
    """Response after transferring booking."""
    id: int
    old_user_id: int
    new_user_id: int
    reason: str
