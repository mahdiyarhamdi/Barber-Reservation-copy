from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.db.session import get_db
from app.api.deps import get_current_user
from app.db.models import User
from app.core.slots import (
    parse_target_tuesday,
    build_slots_for_tuesday,
    annotate_availability
)
from app.api.schemas import SlotsResponse, SlotOut

router = APIRouter(prefix="/v1/slots", tags=["slots"])


@router.get("", response_model=SlotsResponse)
async def get_slots(
    date: Optional[str] = Query(None, description="Target date in YYYY-MM-DD format (must be Tuesday)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get available time slots for a Tuesday.
    
    - If no date provided: returns next Tuesday
    - If date provided: must be a Tuesday, otherwise returns 400
    - Returns 15 slots total (5 morning + 10 afternoon)
    - Considers day locks and existing bookings
    - All authenticated users can access this endpoint
    """
    try:
        # Parse target Tuesday
        tuesday_date = parse_target_tuesday(date)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    
    # Generate raw slots
    raw_slots = build_slots_for_tuesday(tuesday_date)
    
    # Annotate with availability
    annotated_slots = annotate_availability(raw_slots, db, tuesday_date)
    
    # Convert to Pydantic models
    pydantic_slots = []
    available_count = 0
    
    for slot in annotated_slots:
        pydantic_slot = SlotOut(
            start_at_utc=slot.start_at_utc,
            end_at_utc=slot.end_at_utc,
            start_at_local=slot.start_at_local,
            end_at_local=slot.end_at_local,
            available=slot.available,
            reason=slot.reason
        )
        pydantic_slots.append(pydantic_slot)
        
        if slot.available:
            available_count += 1
    
    # Build response
    response = SlotsResponse(
        date_local=tuesday_date.strftime("%Y-%m-%d"),
        timezone="Asia/Tehran",
        total=len(pydantic_slots),
        available=available_count,
        slots=pydantic_slots
    )
    
    return response
