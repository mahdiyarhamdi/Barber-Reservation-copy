import pytest
from datetime import datetime, date, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from zoneinfo import ZoneInfo

from app.main import app
from app.db.session import get_db, engine
from app.db.models import User, Booking, DayLock
from app.core.security import create_access_token
from app.core.slots import parse_target_tuesday, build_slots_for_tuesday, annotate_availability

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

TEHRAN_TZ = ZoneInfo("Asia/Tehran")
TEST_TUESDAY = date(2025, 9, 16)  # A Tuesday for deterministic testing


@pytest.fixture
def db():
    """Get test database session."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def auth_headers():
    """Get authentication headers for testing."""
    # Use existing admin user from seed data
    token = create_access_token(subject=1)  # admin user ID
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def clean_test_data(db):
    """Clean test data before and after tests."""
    # Clean before test
    db.query(Booking).filter(Booking.start_at >= datetime(2025, 9, 16, tzinfo=timezone.utc)).delete()
    db.query(DayLock).filter(DayLock.day == TEST_TUESDAY).delete()
    db.commit()
    
    yield
    
    # Clean after test
    db.query(Booking).filter(Booking.start_at >= datetime(2025, 9, 16, tzinfo=timezone.utc)).delete()
    db.query(DayLock).filter(DayLock.day == TEST_TUESDAY).delete()
    db.commit()


class TestSlotGeneration:
    """Test core slot generation functions."""
    
    def test_parse_next_tuesday_default(self):
        """Test parsing next Tuesday when no date provided."""
        next_tuesday = parse_target_tuesday(None)
        assert next_tuesday.weekday() == 1  # Tuesday
        assert next_tuesday > date.today()
    
    def test_parse_valid_tuesday(self):
        """Test parsing a valid Tuesday date."""
        tuesday_date = parse_target_tuesday("2025-09-16")
        assert tuesday_date == TEST_TUESDAY
        assert tuesday_date.weekday() == 1
    
    def test_parse_non_tuesday_raises_error(self):
        """Test that non-Tuesday dates raise ValueError."""
        with pytest.raises(ValueError, match="is not a Tuesday"):
            parse_target_tuesday("2025-09-17")  # Wednesday
    
    def test_parse_invalid_date_format(self):
        """Test that invalid date format raises ValueError."""
        with pytest.raises(ValueError, match="Invalid date format"):
            parse_target_tuesday("invalid-date")
    
    def test_build_slots_correct_count(self):
        """Test that exactly 15 slots are generated."""
        slots = build_slots_for_tuesday(TEST_TUESDAY)
        assert len(slots) == 15
    
    def test_build_slots_correct_boundaries(self):
        """Test slot boundaries are correct."""
        slots = build_slots_for_tuesday(TEST_TUESDAY)
        
        # Convert first and last slots to Tehran time for verification
        first_slot_tehran = slots[0].start_at_utc.astimezone(TEHRAN_TZ)
        last_slot_tehran = slots[-1].start_at_utc.astimezone(TEHRAN_TZ)
        
        # First slot should start at 09:30 Tehran time
        assert first_slot_tehran.time().strftime("%H:%M") == "09:30"
        
        # Last slot should start at 17:30 Tehran time  
        assert last_slot_tehran.time().strftime("%H:%M") == "17:30"
        
        # Verify no slots in lunch break (12:00-13:00)
        for slot in slots:
            slot_tehran = slot.start_at_utc.astimezone(TEHRAN_TZ)
            slot_time = slot_tehran.time()
            # Should not have slots starting between 12:00 and 12:59
            assert not (slot_time.hour == 12)
    
    def test_annotate_availability_all_available(self, db, clean_test_data):
        """Test that all slots are available when no conflicts."""
        slots = build_slots_for_tuesday(TEST_TUESDAY)
        annotated = annotate_availability(slots, db, TEST_TUESDAY)
        
        assert len(annotated) == 15
        assert all(slot.available for slot in annotated)
        assert all(slot.reason is None for slot in annotated)
    
    def test_annotate_availability_day_locked(self, db, clean_test_data):
        """Test that all slots are unavailable when day is locked."""
        # Create day lock
        day_lock = DayLock(day=TEST_TUESDAY, reason="Holiday")
        db.add(day_lock)
        db.commit()
        
        slots = build_slots_for_tuesday(TEST_TUESDAY)
        annotated = annotate_availability(slots, db, TEST_TUESDAY)
        
        assert len(annotated) == 15
        assert all(not slot.available for slot in annotated)
        assert all(slot.reason == "locked" for slot in annotated)
    
    def test_annotate_availability_with_bookings(self, db, clean_test_data):
        """Test that booked slots are unavailable."""
        slots = build_slots_for_tuesday(TEST_TUESDAY)
        
        # Book the first slot
        first_slot = slots[0]
        booking = Booking(
            user_id=1,  # admin user
            start_at=first_slot.start_at_utc,
            end_at=first_slot.end_at_utc,
            status="reserved"
        )
        db.add(booking)
        db.commit()
        
        annotated = annotate_availability(slots, db, TEST_TUESDAY)
        
        # First slot should be unavailable
        assert not annotated[0].available
        assert annotated[0].reason == "booked"
        
        # Other slots should be available
        assert all(slot.available for slot in annotated[1:])


class TestSlotsAPI:
    """Test slots API endpoints."""
    
    def test_get_slots_requires_auth(self):
        """Test that slots endpoint requires authentication."""
        response = client.get("/api/v1/slots")
        assert response.status_code == 403  # HTTPBearer returns 403 for missing token
    
    def test_get_slots_next_tuesday_default(self, auth_headers, clean_test_data):
        """Test getting next Tuesday slots by default."""
        response = client.get("/api/v1/slots", headers=auth_headers)
        assert response.status_code == 200
        
        data = response.json()
        assert data["total"] == 15
        assert data["available"] == 15
        assert data["timezone"] == "Asia/Tehran"
        assert len(data["slots"]) == 15
        
        # Verify first and last slot times
        first_slot = data["slots"][0]
        last_slot = data["slots"][-1]
        
        assert first_slot["start_at_local"] == "09:30"
        assert last_slot["start_at_local"] == "17:30"
    
    def test_get_slots_specific_tuesday(self, auth_headers, clean_test_data):
        """Test getting slots for a specific Tuesday."""
        response = client.get(
            "/api/v1/slots?date=2025-09-16", 
            headers=auth_headers
        )
        assert response.status_code == 200
        
        data = response.json()
        assert data["date_local"] == "2025-09-16"
        assert data["total"] == 15
        assert data["available"] == 15
    
    def test_get_slots_non_tuesday_returns_400(self, auth_headers):
        """Test that non-Tuesday date returns 400."""
        response = client.get(
            "/api/v1/slots?date=2025-09-17",  # Wednesday
            headers=auth_headers
        )
        assert response.status_code == 400
        assert "not a Tuesday" in response.json()["detail"]
    
    def test_get_slots_invalid_date_format(self, auth_headers):
        """Test that invalid date format returns 400."""
        response = client.get(
            "/api/v1/slots?date=invalid-date",
            headers=auth_headers
        )
        assert response.status_code == 400
        assert "Invalid date format" in response.json()["detail"]
    
    def test_get_slots_with_day_lock(self, auth_headers, db, clean_test_data):
        """Test slots response when day is locked."""
        # Create day lock
        day_lock = DayLock(day=TEST_TUESDAY, reason="Holiday")
        db.add(day_lock)
        db.commit()
        
        response = client.get(
            "/api/v1/slots?date=2025-09-16",
            headers=auth_headers
        )
        assert response.status_code == 200
        
        data = response.json()
        assert data["total"] == 15
        assert data["available"] == 0
        
        # All slots should be locked
        for slot in data["slots"]:
            assert not slot["available"]
            assert slot["reason"] == "locked"
    
    def test_get_slots_with_bookings(self, auth_headers, db, clean_test_data):
        """Test slots response with existing bookings."""
        # Create a booking for 09:30 Tehran time on test Tuesday
        tehran_dt = datetime(2025, 9, 16, 9, 30, tzinfo=TEHRAN_TZ)
        utc_dt = tehran_dt.astimezone(timezone.utc)
        
        booking = Booking(
            user_id=1,  # admin user
            start_at=utc_dt,
            end_at=utc_dt.replace(minute=0, hour=10),  # 10:00 UTC
            status="reserved"
        )
        db.add(booking)
        db.commit()
        
        response = client.get(
            "/api/v1/slots?date=2025-09-16",
            headers=auth_headers
        )
        assert response.status_code == 200
        
        data = response.json()
        assert data["total"] == 15
        assert data["available"] == 14  # One slot booked
        
        # First slot should be booked
        first_slot = data["slots"][0]
        assert not first_slot["available"]
        assert first_slot["reason"] == "booked"
        assert first_slot["start_at_local"] == "09:30"
    
    def test_timezone_conversion_accuracy(self, auth_headers, clean_test_data):
        """Test that timezone conversions are accurate."""
        response = client.get(
            "/api/v1/slots?date=2025-09-16",
            headers=auth_headers
        )
        assert response.status_code == 200
        
        data = response.json()
        
        # Verify a few specific time conversions
        morning_slots = [s for s in data["slots"] if s["start_at_local"].startswith("09")]
        afternoon_slots = [s for s in data["slots"] if s["start_at_local"].startswith("17")]
        
        # Should have morning slots starting at 09:30
        assert any(s["start_at_local"] == "09:30" for s in morning_slots)
        
        # Should have afternoon slot starting at 17:30
        assert any(s["start_at_local"] == "17:30" for s in afternoon_slots)
        
        # Verify UTC times are timezone-aware
        first_slot = data["slots"][0]
        utc_time = datetime.fromisoformat(first_slot["start_at_utc"].replace('Z', '+00:00'))
        assert utc_time.tzinfo is not None
