import pytest
import os
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.db.models import User, AuditLog, RoleEnum
from app.core.security import get_password_hash, create_access_token
from app.api.deps import get_current_user, role_required
from app.core.settings import settings
from app.db.session import engine

# Test database setup - use the same PostgreSQL database for simplicity
# In a real project, you'd use a separate test database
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
def test_users(db):
    """Get existing test users from database."""
    # Use existing seed users from migration
    admin_user = db.query(User).filter(User.username == "admin").first()
    barber_user = db.query(User).filter(User.username == "barber").first()
    
    # Create additional test users if they don't exist
    customer_user = db.query(User).filter(User.username == "customer").first()
    if not customer_user:
        customer_user = User(
            username="customer",
            password_hash=get_password_hash("password123"),
            name="Customer",
            email="customer@local",
            role="customer",
            is_active=True
        )
        db.add(customer_user)
        db.commit()
        db.refresh(customer_user)
    
    inactive_user = db.query(User).filter(User.username == "inactive").first()
    if not inactive_user:
        inactive_user = User(
            username="inactive",
            password_hash=get_password_hash("password123"),
            name="Inactive User",
            email="inactive@local",
            role="customer",
            is_active=False
        )
        db.add(inactive_user)
        db.commit()
        db.refresh(inactive_user)
    
    return {
        "admin": admin_user,
        "barber": barber_user,
        "customer": customer_user,
        "inactive": inactive_user
    }


class TestLogin:
    """Test login endpoint."""
    
    def test_login_success_admin(self, test_users, db):
        """Test successful admin login."""
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "ChangeMe!123"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Check response structure
        assert "access_token" in data
        assert data["access_token"] != ""
        assert data["token_type"] == "bearer"
        assert data["expires_in"] == 3600  # 60 minutes * 60 seconds
        
        # Check user data
        user_data = data["user"]
        assert user_data["username"] == "admin"
        assert user_data["role"] == "admin"
        assert user_data["is_active"] is True
        
        # Check audit log
        audit_entry = db.query(AuditLog).filter(AuditLog.action == "login_success").first()
        assert audit_entry is not None
        assert audit_entry.actor_user_id == test_users["admin"].id
        assert audit_entry.meta["username"] == "admin"
    
    def test_login_wrong_password(self, test_users, db):
        """Test login with wrong password."""
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrongpassword"}
        )
        
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid credentials"
        
        # Check audit log
        audit_entry = db.query(AuditLog).filter(AuditLog.action == "login_failed").first()
        assert audit_entry is not None
        assert audit_entry.meta["username"] == "admin"
        assert audit_entry.meta["reason"] == "wrong_password"
    
    def test_login_unknown_user(self, test_users, db):
        """Test login with unknown username."""
        # Clear previous audit logs for this test
        db.query(AuditLog).filter(AuditLog.action == "login_failed").delete()
        db.commit()
        
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "unknown", "password": "password"}
        )
        
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid credentials"
        
        # Check audit log
        audit_entry = db.query(AuditLog).filter(AuditLog.action == "login_failed").first()
        assert audit_entry is not None
        assert audit_entry.meta["username"] == "unknown"
        assert audit_entry.meta["reason"] == "user_not_found_or_inactive"
    
    def test_login_inactive_user(self, test_users, db):
        """Test login with inactive user."""
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "inactive", "password": "password123"}
        )
        
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid credentials"


class TestMe:
    """Test /me endpoint."""
    
    def test_me_requires_token(self, test_users):
        """Test /me endpoint without token."""
        response = client.get("/api/v1/auth/me")
        assert response.status_code == 403  # HTTPBearer returns 403 when no token
    
    def test_me_invalid_token(self, test_users):
        """Test /me endpoint with invalid token."""
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid_token"}
        )
        assert response.status_code == 401
    
    def test_me_success(self, test_users):
        """Test /me endpoint with valid token."""
        # Create valid token
        token = create_access_token(subject=test_users["admin"].id)
        
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["username"] == "admin"
        assert data["role"] == "admin"
        assert data["is_active"] is True
        assert data["name"] == "Administrator"
        assert data["email"] == "admin@local"


class TestRBAC:
    """Test Role-Based Access Control."""
    
    def test_role_guard_forbidden(self, test_users):
        """Test role guard denies access to wrong role."""
        from fastapi import APIRouter, Depends
        from app.api.deps import role_required
        
        # Create a test router with admin-only endpoint
        test_router = APIRouter()
        
        @test_router.get("/admin-only")
        async def admin_only_endpoint(user: User = Depends(role_required("admin"))):
            return {"message": "admin access granted"}
        
        # Add test router to app temporarily
        app.include_router(test_router, prefix="/test")
        
        try:
            # Test with barber token (should be forbidden)
            barber_token = create_access_token(subject=test_users["barber"].id)
            
            response = client.get(
                "/test/admin-only",
                headers={"Authorization": f"Bearer {barber_token}"}
            )
            
            assert response.status_code == 403
            assert response.json()["detail"] == "Operation not permitted"
            
            # Test with admin token (should succeed)
            admin_token = create_access_token(subject=test_users["admin"].id)
            
            response = client.get(
                "/test/admin-only",
                headers={"Authorization": f"Bearer {admin_token}"}
            )
            
            assert response.status_code == 200
            assert response.json()["message"] == "admin access granted"
            
        finally:
            # Remove test router
            app.router.routes = [r for r in app.router.routes if not (hasattr(r, 'path') and r.path.startswith('/test'))]
    
    def test_role_required_multiple_roles(self, test_users):
        """Test role guard with multiple allowed roles."""
        from fastapi import APIRouter, Depends
        from app.api.deps import role_required
        
        # Create a test router with admin or barber endpoint
        test_router = APIRouter()
        
        @test_router.get("/admin-or-barber")
        async def admin_or_barber_endpoint(user: User = Depends(role_required([RoleEnum.admin, RoleEnum.barber]))):
            return {"message": f"{user.role} access granted"}
        
        # Add test router to app temporarily
        app.include_router(test_router, prefix="/test2")
        
        try:
            # Test with customer token (should be forbidden)
            customer_token = create_access_token(subject=test_users["customer"].id)
            
            response = client.get(
                "/test2/admin-or-barber",
                headers={"Authorization": f"Bearer {customer_token}"}
            )
            
            assert response.status_code == 403
            
            # Test with barber token (should succeed)
            barber_token = create_access_token(subject=test_users["barber"].id)
            
            response = client.get(
                "/test2/admin-or-barber",
                headers={"Authorization": f"Bearer {barber_token}"}
            )
            
            assert response.status_code == 200
            assert response.json()["message"] == "barber access granted"
            
        finally:
            # Remove test router
            app.router.routes = [r for r in app.router.routes if not (hasattr(r, 'path') and r.path.startswith('/test2'))]


class TestAuditLog:
    """Test audit logging functionality."""
    
    def test_audit_log_created_on_login(self, test_users, db):
        """Test that audit log entries are created on login attempts."""
        # Clear existing audit logs
        db.query(AuditLog).delete()
        db.commit()
        
        # Successful login
        client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "ChangeMe!123"}
        )
        
        # Failed login
        client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong"}
        )
        
        # Check audit logs
        audit_logs = db.query(AuditLog).order_by(AuditLog.created_at).all()
        
        assert len(audit_logs) == 2
        
        success_log = audit_logs[0]
        assert success_log.action == "login_success"
        assert success_log.actor_user_id == test_users["admin"].id
        assert success_log.meta["username"] == "admin"
        
        failed_log = audit_logs[1]
        assert failed_log.action == "login_failed"
        assert failed_log.meta["username"] == "admin"
        assert failed_log.meta["reason"] == "wrong_password"
