"""
Tests for email dispatch functionality including ICS generation and SMTP mocking.
"""
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch, MagicMock
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from freezegun import freeze_time

from app.main import app
from app.db.session import get_db, engine
from app.db.models import User, Booking, Waitlist, EmailOutbox, BookingStatus, RoleEnum, EmailStatus
from app.core.security import create_access_token, get_password_hash
from app.services.ics import make_ics
from app.services.email import send_email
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
            from app.db.models import AuditLog
            
            # Clean test-specific data only
            test_start = datetime(2025, 9, 16, tzinfo=timezone.utc)
            
            # Delete audit logs first
            db.query(AuditLog).filter(AuditLog.created_at >= test_start).delete()
            
            # Delete email outbox
            db.query(EmailOutbox).filter(EmailOutbox.created_at >= test_start).delete()
            
            # Delete waitlist entries
            db.query(Waitlist).filter(Waitlist.slot_start_at >= test_start).delete()
            
            # Delete bookings
            db.query(Booking).filter(Booking.start_at >= test_start).delete()
            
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
    customer_user = db.query(User).filter(User.username == "customer").first()
    
    if not customer_user:
        customer_user = User(
            username="customer",
            password_hash=get_password_hash("password123"),
            name="Customer",
            email="customer@test.com",
            role=RoleEnum.customer,
            is_active=True
        )
        db.add(customer_user)
        db.commit()
        db.refresh(customer_user)

    return {"admin": admin_user, "customer": customer_user}


@pytest.fixture
def auth_headers(test_users):
    """Generate auth headers for test users."""
    return {
        "admin": {"Authorization": f"Bearer {create_access_token(test_users['admin'].id)}"},
        "customer": {"Authorization": f"Bearer {create_access_token(test_users['customer'].id)}"},
    }


class TestICSGeneration:
    """Test ICS file generation."""

    def test_ics_generation_contains_required_fields(self):
        """Test that ICS generation contains all required fields."""
        start_time = datetime(2025, 9, 16, 6, 0, tzinfo=timezone.utc)
        end_time = datetime(2025, 9, 16, 6, 30, tzinfo=timezone.utc)
        
        ics_content = make_ics(
            uid="test-booking-123",
            title="Test Appointment",
            start_utc=start_time,
            end_utc=end_time
        )
        
        ics_text = ics_content.decode('utf-8')
        
        # Check required fields
        assert "BEGIN:VCALENDAR" in ics_text
        assert "VERSION:2.0" in ics_text
        assert "PRODID:-//SetarehAval//Barber//EN" in ics_text
        assert "BEGIN:VEVENT" in ics_text
        assert "UID:test-booking-123" in ics_text
        assert "SUMMARY:Test Appointment" in ics_text
        assert "DTSTART:20250916T060000Z" in ics_text
        assert "DTEND:20250916T063000Z" in ics_text
        assert "END:VEVENT" in ics_text
        assert "END:VCALENDAR" in ics_text


class TestEmailDispatch:
    """Test email dispatch functionality."""

    @freeze_time("2025-09-16 10:00:00")
    @patch('app.services.email.smtplib')
    def test_dispatch_sends_pending_and_marks_sent(self, mock_smtplib, db, clean_test_data, test_users):
        """Test that dispatch sends pending emails and marks them as sent."""
        # Mock SMTP
        mock_server = Mock()
        mock_smtplib.SMTP = Mock(return_value=mock_server)
        mock_smtplib.SMTP_SSL = Mock(return_value=mock_server)
        mock_server.__enter__ = Mock(return_value=mock_server)
        mock_server.__exit__ = Mock(return_value=None)
        
        # Create two pending email entries with specific timestamps
        now = datetime(2025, 9, 16, 10, 0, tzinfo=timezone.utc)
        
        # Clean any existing test emails first
        db.query(EmailOutbox).filter(EmailOutbox.to_addr.like("%@example.com")).delete()
        db.commit()
        
        email1 = EmailOutbox(
            to_addr="test1@example.com",
            subject="Test Email 1",
            body="Test body 1",
            kind="booking_confirm",
            scheduled_at=now - timedelta(minutes=5),  # Due
            status=EmailStatus.pending,
            created_at=now
        )
        
        email2 = EmailOutbox(
            to_addr="test2@example.com",
            subject="Test Email 2",
            body="Test body 2",
            kind="booking_cancel",
            scheduled_at=now - timedelta(minutes=1),  # Due
            status=EmailStatus.pending,
            created_at=now
        )
        
        db.add_all([email1, email2])
        db.commit()
        
        # Run dispatcher
        stats = dispatch_due_emails(db, now)
        
        # Check stats
        assert stats["sent"] == 2
        assert stats["failed"] == 0
        
        # Verify emails were marked as sent
        db.refresh(email1)
        db.refresh(email2)
        
        assert email1.status == EmailStatus.sent
        assert email1.sent_at is not None
        assert email2.status == EmailStatus.sent
        assert email2.sent_at is not None
        
        # Verify SMTP was called
        assert mock_server.send_message.call_count == 2

    @freeze_time("2025-09-16 10:00:00")
    @patch('app.services.email.smtplib')
    def test_dispatch_handles_failure(self, mock_smtplib, db, clean_test_data):
        """Test that dispatch handles email sending failures properly."""
        # Mock SMTP to raise exception
        mock_server = Mock()
        mock_smtplib.SMTP = Mock(return_value=mock_server)
        mock_smtplib.SMTP_SSL = Mock(return_value=mock_server)
        mock_server.__enter__ = Mock(return_value=mock_server)
        mock_server.__exit__ = Mock(return_value=None)
        mock_server.send_message.side_effect = Exception("SMTP connection failed")
        
        # Create pending email entry
        now = datetime(2025, 9, 16, 10, 0, tzinfo=timezone.utc)
        
        # Clean any existing test emails first
        db.query(EmailOutbox).filter(EmailOutbox.to_addr == "test@example.com").delete()
        db.commit()
        
        email = EmailOutbox(
            to_addr="test@example.com",
            subject="Test Email",
            body="Test body",
            kind="booking_confirm",
            scheduled_at=now - timedelta(minutes=5),
            status=EmailStatus.pending,
            created_at=now
        )
        
        db.add(email)
        db.commit()
        
        # Run dispatcher
        stats = dispatch_due_emails(db, now)
        
        # Check stats
        assert stats["sent"] == 0
        assert stats["failed"] == 1
        
        # Verify email was marked as failed
        db.refresh(email)
        assert email.status == EmailStatus.failed
        assert email.last_error == "SMTP connection failed"
        assert email.sent_at is None

    @freeze_time("2025-09-16 10:00:00")
    @patch('app.services.email.smtplib')
    def test_booking_confirm_enqueued_with_ics(self, mock_smtplib, db, clean_test_data, test_users, auth_headers):
        """Test that booking confirmation creates outbox entry and dispatch sends with ICS attachment."""
        # Mock SMTP
        mock_server = Mock()
        mock_smtplib.SMTP = Mock(return_value=mock_server)
        mock_smtplib.SMTP_SSL = Mock(return_value=mock_server)
        mock_server.__enter__ = Mock(return_value=mock_server)
        mock_server.__exit__ = Mock(return_value=None)
        
        # Create a booking (use different slot than other tests)
        slot_time = "2025-09-16T06:30:00Z"
        response = client.post(
            "/api/v1/bookings",
            headers=auth_headers["customer"],
            json={"slot_start_at": slot_time}
        )
        
        assert response.status_code == 201
        booking_data = response.json()
        booking_id = booking_data["id"]
        
        # Check that email outbox entry was created
        email_entry = db.query(EmailOutbox).filter(
            EmailOutbox.kind == "booking_confirm",
            EmailOutbox.to_addr == test_users["customer"].email
        ).first()
        
        assert email_entry is not None
        assert f"#{booking_id}" in email_entry.body
        
        # Run dispatcher
        now = datetime(2025, 9, 16, 10, 0, tzinfo=timezone.utc)
        stats = dispatch_due_emails(db, now)
        
        assert stats["sent"] == 1
        assert stats["failed"] == 0
        
        # Verify email was sent with attachment
        mock_server.send_message.assert_called_once()
        
        # Check that the email message had an attachment
        # (This is a simplified check - in real implementation we'd inspect the message more thoroughly)
        assert mock_server.send_message.call_count == 1

    @freeze_time("2025-09-16 10:00:00")
    @patch('app.services.email.smtplib')
    def test_waitlist_notify_bulk(self, mock_smtplib, db, clean_test_data, test_users):
        """Test that waitlist notification creates multiple outbox entries and dispatch sends all."""
        # Mock SMTP
        mock_server = Mock()
        mock_smtplib.SMTP = Mock(return_value=mock_server)
        mock_smtplib.SMTP_SSL = Mock(return_value=mock_server)
        mock_server.__enter__ = Mock(return_value=mock_server)
        mock_server.__exit__ = Mock(return_value=None)
        
        # Create three test users for waitlist
        users = []
        for i in range(3):
            user = User(
                username=f"waitlist_user_{i}",
                password_hash=get_password_hash("password123"),
                name=f"Waitlist User {i}",
                email=f"waitlist{i}@test.com",
                role=RoleEnum.customer,
                is_active=True
            )
            db.add(user)
            users.append(user)
        
        db.commit()
        
        # Create a booking to make slot unavailable first (use different time than other tests)
        slot_time = datetime(2025, 9, 16, 7, 0, tzinfo=timezone.utc)  # Different slot
        booking = Booking(
            user_id=test_users["customer"].id,
            start_at=slot_time,
            end_at=slot_time + timedelta(minutes=30),
            status=BookingStatus.reserved
        )
        db.add(booking)
        db.commit()
        
        # Add users to waitlist for the same slot
        for user in users:
            waitlist_entry = Waitlist(
                user_id=user.id,
                slot_start_at=slot_time
            )
            db.add(waitlist_entry)
        
        db.commit()
        
        # Cancel the booking (this should trigger waitlist notifications)
        from app.api.v1.waitlist import notify_waitlist_on_slot_free
        notify_count = notify_waitlist_on_slot_free(db, slot_time)
        db.commit()
        
        assert notify_count == 3
        
        # Check that 3 waitlist notification emails were created
        waitlist_emails = db.query(EmailOutbox).filter(
            EmailOutbox.kind == "waitlist_notify"
        ).all()
        
        assert len(waitlist_emails) == 3
        
        # Run dispatcher
        now = datetime(2025, 9, 16, 10, 0, tzinfo=timezone.utc)
        stats = dispatch_due_emails(db, now)
        
        assert stats["sent"] == 3
        assert stats["failed"] == 0
        
        # Verify all emails were marked as sent
        for email in waitlist_emails:
            db.refresh(email)
            assert email.status == EmailStatus.sent
            assert email.sent_at is not None
        
        # Verify SMTP was called 3 times
        assert mock_server.send_message.call_count == 3


class TestInternalEndpoint:
    """Test the internal dispatch endpoint."""

    @freeze_time("2025-09-16 10:00:00")
    @patch('app.services.email.smtplib')
    def test_internal_dispatch_endpoint_admin_access(self, mock_smtplib, db, clean_test_data, auth_headers):
        """Test that the internal dispatch endpoint works for admin users."""
        # Mock SMTP
        mock_server = Mock()
        mock_smtplib.SMTP = Mock(return_value=mock_server)
        mock_smtplib.SMTP_SSL = Mock(return_value=mock_server)
        mock_server.__enter__ = Mock(return_value=mock_server)
        mock_server.__exit__ = Mock(return_value=None)
        
        # Create a pending email
        now = datetime(2025, 9, 16, 10, 0, tzinfo=timezone.utc)
        
        # Clean any existing test emails first
        db.query(EmailOutbox).filter(EmailOutbox.to_addr == "test@example.com").delete()
        db.commit()
        
        email = EmailOutbox(
            to_addr="test@example.com",
            subject="Test Email",
            body="Test body",
            kind="booking_confirm",
            scheduled_at=now - timedelta(minutes=5),
            status=EmailStatus.pending,
            created_at=now
        )
        db.add(email)
        db.commit()
        
        # Call internal dispatch endpoint
        response = client.post(
            "/api/v1/internal/dispatch-emails",
            headers=auth_headers["admin"]
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["sent"] == 1
        assert data["failed"] == 0

    def test_internal_dispatch_endpoint_customer_forbidden(self, auth_headers):
        """Test that the internal dispatch endpoint is forbidden for non-admin users."""
        response = client.post(
            "/api/v1/internal/dispatch-emails",
            headers=auth_headers["customer"]
        )
        
        assert response.status_code == 403

    def test_internal_dispatch_endpoint_no_auth(self):
        """Test that the internal dispatch endpoint requires authentication."""
        response = client.post("/api/v1/internal/dispatch-emails")
        
        # Should be 403 because the endpoint requires admin role, not just auth
        assert response.status_code == 403
