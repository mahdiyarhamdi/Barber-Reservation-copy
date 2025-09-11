from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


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
