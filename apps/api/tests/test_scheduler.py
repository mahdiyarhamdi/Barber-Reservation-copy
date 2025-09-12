"""
Tests for booking reminder scheduler functionality.
"""
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from freezegun import freeze_time

from app.main import app
from app.db.session import get_db, engine
from app.db.models import User, Booking, EmailOutbox, BookingStatus, RoleEnum, EmailStatus
from app.core.security import create_access_token, get_password_hash
from app.core.notifications import enqueue_booking_reminder, cancel_pending_reminders_for_booking
from app.workers.dispatch import dispatch_due_emails

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

# Different Tuesday slots for different tests to avoid conflicts
TEST_TUESDAY_1 = datetime(2025, 9, 16, 6, 0, tzinfo=timezone.utc)  # 06:00 UTC
TEST_TUESDAY_2 = datetime(2025, 9, 16, 6, 15, tzinfo=timezone.utc)  # 06:15 UTC  
TEST_TUESDAY_3 = datetime(2025, 9, 16, 6, 30, tzinfo=timezone.utc)  # 06:30 UTC
TEST_TUESDAY_4 = datetime(2025, 9, 16, 6, 45, tzinfo=timezone.utc)  # 06:45 UTC
TEST_TUESDAY_5 = datetime(2025, 9, 16, 7, 0, tzinfo=timezone.utc)   # 07:00 UTC
TEST_TUESDAY_6 = datetime(2025, 9, 16, 7, 15, tzinfo=timezone.utc)  # 07:15 UTC
TEST_TUESDAY_7 = datetime(2025, 9, 16, 7, 30, tzinfo=timezone.utc)  # 07:30 UTC
TEST_TUESDAY_8 = datetime(2025, 9, 16, 7, 45, tzinfo=timezone.utc)  # 07:45 UTC

# Another valid Tuesday for range testing
TEST_TUESDAY_OTHER = datetime(2025, 9, 23, 6, 0, tzinfo=timezone.utc)  # Different Tuesday


@pytest.fixture
def db():
    """Get test database session."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def clean_test_data(db):
    """Clean test data before and after tests."""
    def cleanup():
        try:
            # Delete in correct order to respect foreign key constraints
            from app.db.models import AuditLog, Waitlist, DayLock
            
            # Clean test-specific data created during tests
            test_start = datetime(2025, 9, 16, tzinfo=timezone.utc)
            test_end = datetime(2025, 9, 30, tzinfo=timezone.utc)  # Include other test dates
            
            # Delete audit logs first (they reference bookings)
            db.query(AuditLog).filter(
                AuditLog.created_at >= test_start,
                AuditLog.created_at <= test_end
            ).delete(synchronize_session=False)
            
            # Delete email outbox entries (they reference bookings)
            db.query(EmailOutbox).filter(
                EmailOutbox.created_at >= test_start,
                EmailOutbox.created_at <= test_end
            ).delete(synchronize_session=False)
            
            # Delete waitlist entries
            db.query(Waitlist).filter(
                Waitlist.slot_start_at >= test_start,
                Waitlist.slot_start_at <= test_end
            ).delete(synchronize_session=False)
            
            # Delete day locks
            db.query(DayLock).filter(
                DayLock.day >= test_start.date(),
                DayLock.day <= test_end.date()
            ).delete(synchronize_session=False)
            
            # Finally delete bookings
            db.query(Booking).filter(
                Booking.start_at >= test_start,
                Booking.start_at <= test_end
            ).delete(synchronize_session=False)
            
            db.commit()
        except Exception as e:
            print(f"Cleanup error: {e}")
            db.rollback()

    # Clean before test
    cleanup()
    yield
    # Clean after test
    cleanup()


@pytest.fixture
def test_users(db):
    """Get test users from seed data."""
    admin_user = db.query(User).filter(User.username == "admin").first()
    
    # Create multiple customer users to avoid unique constraint violations
    users = {"admin": admin_user}
    
    for i in range(1, 8):  # Create customer1 through customer7
        username = f"customer{i}"
        user = db.query(User).filter(User.username == username).first()
        
        if not user:
            user = User(
                username=username,
                password_hash=get_password_hash("password123"),
                name=f"Customer {i}",
                email=f"customer{i}@test.com",
                role=RoleEnum.customer,
                is_active=True
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        
        users[f"customer{i}"] = user

    return users


@pytest.fixture
def auth_headers(test_users):
    """Generate auth headers for test users."""
    headers = {"admin": {"Authorization": f"Bearer {create_access_token(test_users['admin'].id)}"}}
    
    for i in range(1, 8):
        key = f"customer{i}"
        headers[key] = {"Authorization": f"Bearer {create_access_token(test_users[key].id)}"}
    
    return headers


class TestReminderEnqueue:
    """Test reminder enqueue functionality."""

    def test_enqueue_on_create(self, db, clean_test_data, test_users):
        """Test that creating a booking enqueues a 30-minute reminder."""
        booking = Booking(
            user_id=test_users["customer1"].id,
            start_at=TEST_TUESDAY_1,
            end_at=TEST_TUESDAY_1 + timedelta(minutes=30),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        # Enqueue reminder
        reminder = enqueue_booking_reminder(db, booking)
        db.commit()

        assert reminder is not None
        assert reminder.kind == "booking_reminder"
        assert reminder.to_addr == test_users["customer1"].email
        assert reminder.booking_id == booking.id
        assert reminder.dedupe_key == f"booking:{booking.id}:booking_reminder"
        
        # Check scheduled time is 30 minutes before booking
        expected_time = booking.start_at - timedelta(minutes=30)
        assert reminder.scheduled_at == expected_time
        
        # Check email content
        assert "یادآوری رزرو شما" in reminder.subject
        assert "2025-09-16" in reminder.body  # Tehran date
        assert "09:30" in reminder.body  # Tehran time

    def test_idempotent_on_recreate(self, db, clean_test_data, test_users):
        """Test that creating multiple reminders for the same booking is idempotent."""
        booking = Booking(
            user_id=test_users["customer2"].id,  # Use different user
            start_at=TEST_TUESDAY_2,
            end_at=TEST_TUESDAY_2 + timedelta(minutes=30),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        # First enqueue
        reminder1 = enqueue_booking_reminder(db, booking)
        db.commit()

        # Second enqueue (should return existing)
        reminder2 = enqueue_booking_reminder(db, booking)

        assert reminder1 is not None
        assert reminder2 is not None
        assert reminder1.id == reminder2.id  # Same reminder returned
        
        # Check only one reminder exists in database
        count = db.query(EmailOutbox).filter(
            EmailOutbox.dedupe_key == f"booking:{booking.id}:booking_reminder"
        ).count()
        assert count == 1

    def test_no_reminder_for_cancelled_booking(self, db, clean_test_data, test_users):
        """Test that cancelled bookings don't get reminders."""
        booking = Booking(
            user_id=test_users["customer3"].id,  # Use customer3
            start_at=TEST_TUESDAY_3,
            end_at=TEST_TUESDAY_3 + timedelta(minutes=30),
            status=BookingStatus.cancelled
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        # Try to enqueue reminder
        reminder = enqueue_booking_reminder(db, booking)

        assert reminder is None


class TestReminderInvalidation:
    """Test reminder invalidation on cancel/transfer."""

    def test_invalidate_on_cancel(self, db, clean_test_data, test_users):
        """Test that cancelling a booking invalidates pending reminders."""
        # Create booking with reminder
        booking = Booking(
            user_id=test_users["customer4"].id,
            start_at=TEST_TUESDAY_4,
            end_at=TEST_TUESDAY_4 + timedelta(minutes=30),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        reminder = enqueue_booking_reminder(db, booking)
        db.commit()
        
        assert reminder.status == EmailStatus.pending

        # Cancel reminders
        cancel_pending_reminders_for_booking(db, booking.id, "cancelled")
        db.commit()
        
        # Check reminder is now failed
        db.refresh(reminder)
        assert reminder.status == EmailStatus.failed
        assert reminder.last_error == "cancelled"

    @freeze_time("2025-09-16 05:00:00")  # 1 hour before booking
    def test_booking_create_via_api_enqueues_reminder(self, auth_headers, test_users, db, clean_test_data):
        """Test that creating booking via API enqueues reminder."""
        response = client.post(
            "/api/v1/bookings",
            headers=auth_headers["customer5"],
            json={"slot_start_at": "2025-09-16T07:00:00Z"}  # Use TEST_TUESDAY_5 slot
        )
        
        assert response.status_code == 201
        booking_data = response.json()

        # Check reminder was created
        reminder = db.query(EmailOutbox).filter(
            EmailOutbox.kind == "booking_reminder",
            EmailOutbox.booking_id == booking_data["id"]
        ).first()

        assert reminder is not None
        assert reminder.to_addr == test_users["customer5"].email
        assert reminder.scheduled_at == datetime(2025, 9, 16, 6, 30, tzinfo=timezone.utc)  # 30 min before 07:00

    @freeze_time("2025-09-16 05:00:00")
    def test_booking_cancel_via_api_invalidates_reminder(self, auth_headers, test_users, db, clean_test_data):
        """Test that cancelling booking via API invalidates reminders."""
        # Create booking first
        response = client.post(
            "/api/v1/bookings",
            headers=auth_headers["customer6"],
            json={"slot_start_at": "2025-09-16T07:15:00Z"}  # Use TEST_TUESDAY_6 slot
        )
        
        assert response.status_code == 201
        booking_data = response.json()
        booking_id = booking_data["id"]

        # Verify reminder exists
        reminder = db.query(EmailOutbox).filter(
            EmailOutbox.kind == "booking_reminder",
            EmailOutbox.booking_id == booking_id
        ).first()
        assert reminder is not None
        assert reminder.status == EmailStatus.pending

        # Cancel booking
        response = client.delete(
            f"/api/v1/bookings/{booking_id}",
            headers=auth_headers["customer6"]
        )
        assert response.status_code == 204

        # Check reminder is invalidated
        db.refresh(reminder)
        assert reminder.status == EmailStatus.failed
        assert reminder.last_error == "cancelled"


class TestDispatcherGuard:
    """Test dispatcher guard for reminder validation."""

    @freeze_time("2025-09-16 05:35:00")  # 25 minutes before booking
    @patch('app.services.email.smtplib')
    def test_guard_allows_valid_reminder(self, mock_smtplib, db, clean_test_data, test_users):
        """Test that dispatcher sends valid reminders."""
        # Mock SMTP
        mock_server = mock_smtplib.SMTP.return_value.__enter__.return_value

        # Create booking and reminder
        booking = Booking(
            user_id=test_users["customer7"].id,
            start_at=TEST_TUESDAY_7,  # 2025-09-16T07:30:00Z
            end_at=TEST_TUESDAY_7 + timedelta(minutes=30),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        reminder = enqueue_booking_reminder(db, booking)
        db.commit()

        # Run dispatcher
        now_utc = datetime(2025, 9, 16, 5, 35, tzinfo=timezone.utc)
        stats = dispatch_due_emails(db, now_utc)

        assert stats["sent"] == 1
        assert stats["failed"] == 0
        assert mock_server.send_message.call_count == 1

    @freeze_time("2025-09-16 05:35:00")
    @patch('app.services.email.smtplib')
    def test_guard_blocks_cancelled_booking_reminder(self, mock_smtplib, db, clean_test_data, test_users):
        """Test that dispatcher doesn't send reminders for cancelled bookings."""
        # Create booking and reminder
        booking = Booking(
            user_id=test_users["customer1"].id,
            start_at=TEST_TUESDAY_8,
            end_at=TEST_TUESDAY_8 + timedelta(minutes=30),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        reminder = enqueue_booking_reminder(db, booking)
        db.commit()

        # Cancel booking but leave reminder as pending (simulating race condition)
        booking.status = BookingStatus.cancelled
        db.commit()

        # Run dispatcher
        now_utc = datetime(2025, 9, 16, 5, 35, tzinfo=timezone.utc)
        stats = dispatch_due_emails(db, now_utc)

        assert stats["sent"] == 0
        assert stats["failed"] == 1
        
        # Check reminder was marked as failed
        db.refresh(reminder)
        assert reminder.status == EmailStatus.failed
        assert reminder.last_error == "stale_or_invalid_reminder"

    @freeze_time("2025-09-16 08:05:00")  # 5 minutes after booking start
    @patch('app.services.email.smtplib')
    def test_guard_blocks_past_booking_reminder(self, mock_smtplib, db, clean_test_data, test_users):
        """Test that dispatcher doesn't send reminders for past bookings."""
        # Create booking and reminder
        booking = Booking(
            user_id=test_users["customer1"].id,
            start_at=datetime(2025, 9, 16, 8, 0, tzinfo=timezone.utc),  # 08:00 UTC (in the past now)
            end_at=datetime(2025, 9, 16, 8, 30, tzinfo=timezone.utc),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        reminder = enqueue_booking_reminder(db, booking)
        db.commit()

        # Run dispatcher after booking time has passed
        now_utc = datetime(2025, 9, 16, 8, 5, tzinfo=timezone.utc)
        stats = dispatch_due_emails(db, now_utc)

        assert stats["sent"] == 0
        assert stats["failed"] == 1
        
        # Check reminder was marked as failed
        db.refresh(reminder)
        assert reminder.status == EmailStatus.failed
        assert reminder.last_error == "stale_or_invalid_reminder"


class TestReconcileEndpoint:
    """Test the reconcile reminders endpoint."""

    def test_reconcile_creates_missing_reminders(self, auth_headers, db, clean_test_data, test_users):
        """Test that reconcile creates missing reminders for future bookings."""
        # Create booking without reminder
        booking = Booking(
            user_id=test_users["customer1"].id,
            start_at=datetime(2025, 9, 16, 9, 0, tzinfo=timezone.utc),  # Unique slot
            end_at=datetime(2025, 9, 16, 9, 30, tzinfo=timezone.utc),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        # Verify no reminder exists
        reminder_count = db.query(EmailOutbox).filter(
            EmailOutbox.kind == "booking_reminder",
            EmailOutbox.booking_id == booking.id
        ).count()
        assert reminder_count == 0

        # Call reconcile endpoint
        response = client.post(
            "/api/v1/internal/reconcile-reminders",
            headers=auth_headers["admin"]
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["created"] == 1
        assert data["skipped"] == 0

        # Verify reminder was created
        reminder = db.query(EmailOutbox).filter(
            EmailOutbox.kind == "booking_reminder",
            EmailOutbox.booking_id == booking.id
        ).first()
        assert reminder is not None

    def test_reconcile_skips_existing_reminders(self, auth_headers, db, clean_test_data, test_users):
        """Test that reconcile skips bookings that already have reminders."""
        # Create booking with reminder
        booking = Booking(
            user_id=test_users["customer1"].id,
            start_at=datetime(2025, 9, 16, 9, 15, tzinfo=timezone.utc),  # Unique slot
            end_at=datetime(2025, 9, 16, 9, 45, tzinfo=timezone.utc),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)

        # Create reminder
        enqueue_booking_reminder(db, booking)
        db.commit()

        # Call reconcile endpoint
        response = client.post(
            "/api/v1/internal/reconcile-reminders",
            headers=auth_headers["admin"]
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["created"] == 0
        assert data["skipped"] == 1

    def test_reconcile_with_date_range(self, auth_headers, db, clean_test_data, test_users):
        """Test reconcile with specific date range."""
        # Create booking outside range (different Tuesday)
        old_booking = Booking(
            user_id=test_users["customer1"].id,
            start_at=TEST_TUESDAY_OTHER,  # 2025-09-23 (outside range)
            end_at=TEST_TUESDAY_OTHER + timedelta(minutes=30),
            status=BookingStatus.reserved
        )
        db.add(old_booking)
        
        # Create booking in range
        new_booking = Booking(
            user_id=test_users["customer1"].id,
            start_at=datetime(2025, 9, 16, 9, 30, tzinfo=timezone.utc),  # In range
            end_at=datetime(2025, 9, 16, 10, 0, tzinfo=timezone.utc),
            status=BookingStatus.reserved
        )
        db.add(new_booking)
        db.commit()

        # Call reconcile with date range
        response = client.post(
            "/api/v1/internal/reconcile-reminders",
            headers=auth_headers["admin"],
            json={
                "from_date": "2025-09-16",
                "to_date": "2025-09-16"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["created"] == 1  # Only new_booking should be processed

    def test_reconcile_auth_required(self, auth_headers):
        """Test that reconcile endpoint requires admin authentication."""
        # Test with customer token
        response = client.post(
            "/api/v1/internal/reconcile-reminders",
            headers=auth_headers["customer1"]
        )
        assert response.status_code == 403

        # Test with no token
        response = client.post("/api/v1/internal/reconcile-reminders")
        assert response.status_code == 403
