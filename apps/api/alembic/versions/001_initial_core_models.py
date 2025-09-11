"""Initial core models and seed data

Revision ID: 001
Revises: 
Create Date: 2024-09-11 20:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from passlib.context import CryptContext

# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def upgrade() -> None:
    # Create all types and tables with raw SQL
    op.execute("""
        -- Create enum types
        CREATE TYPE roleenum AS ENUM ('customer', 'barber', 'admin');
        CREATE TYPE bookingstatus AS ENUM ('reserved', 'done', 'cancelled', 'no_show');
        CREATE TYPE emailstatus AS ENUM ('pending', 'sent', 'failed');

        -- Create users table
        CREATE TABLE users (
            id SERIAL PRIMARY KEY,
            username VARCHAR NOT NULL UNIQUE,
            password_hash VARCHAR NOT NULL,
            name VARCHAR NOT NULL,
            email VARCHAR UNIQUE,
            role roleenum NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX ix_users_username ON users(username);
        CREATE INDEX ix_users_email ON users(email);

        -- Create bookings table
        CREATE TABLE bookings (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            start_at TIMESTAMPTZ NOT NULL UNIQUE,
            end_at TIMESTAMPTZ NOT NULL,
            status bookingstatus NOT NULL DEFAULT 'reserved',
            created_by INTEGER REFERENCES users(id),
            cancelled_by INTEGER REFERENCES users(id),
            cancelled_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX ix_bookings_user_id ON bookings(user_id);
        CREATE INDEX ix_bookings_start_at ON bookings(start_at);
        CREATE INDEX ix_bookings_end_at ON bookings(end_at);

        -- Create unique index for "1 booking per day per user" constraint
        CREATE UNIQUE INDEX ux_bookings_user_day_tehran
        ON bookings (user_id, (date((start_at AT TIME ZONE 'Asia/Tehran'))))
        WHERE status IN ('reserved','done');

        -- Create waitlist table
        CREATE TABLE waitlist (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            slot_start_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX ix_waitlist_user_id ON waitlist(user_id);
        CREATE INDEX ix_waitlist_slot_start_at ON waitlist(slot_start_at);

        -- Create day_locks table
        CREATE TABLE day_locks (
            id SERIAL PRIMARY KEY,
            day DATE NOT NULL UNIQUE,
            reason TEXT,
            locked_by INTEGER REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX ix_day_locks_day ON day_locks(day);

        -- Create audit_log table
        CREATE TABLE audit_log (
            id SERIAL PRIMARY KEY,
            action VARCHAR(64) NOT NULL,
            actor_user_id INTEGER REFERENCES users(id),
            booking_id INTEGER REFERENCES bookings(id),
            meta JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX ix_audit_log_action ON audit_log(action);
        CREATE INDEX ix_audit_log_created_at ON audit_log(created_at DESC);

        -- Create email_outbox table
        CREATE TABLE email_outbox (
            id SERIAL PRIMARY KEY,
            to_addr TEXT NOT NULL,
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            kind VARCHAR(32) NOT NULL,
            scheduled_at TIMESTAMPTZ NOT NULL,
            sent_at TIMESTAMPTZ,
            status emailstatus NOT NULL DEFAULT 'pending',
            last_error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX ix_email_outbox_scheduled_at ON email_outbox(scheduled_at);

        -- Create booking_holds table
        CREATE TABLE booking_holds (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            slot_start_at TIMESTAMPTZ NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX ix_booking_holds_user_id ON booking_holds(user_id);
        CREATE INDEX ix_booking_holds_slot_start_at ON booking_holds(slot_start_at);
        CREATE INDEX ix_booking_holds_expires_at ON booking_holds(expires_at);
    """)

    # Seed initial users
    admin_hash = pwd_context.hash("ChangeMe!123")
    barber_hash = pwd_context.hash("ChangeMe!123")
    
    op.execute(f"""
        INSERT INTO users (username, password_hash, name, email, role, is_active)
        VALUES
        ('admin', '{admin_hash}', 'Administrator', 'admin@local', 'admin', true),
        ('barber', '{barber_hash}', 'Barber', 'barber@local', 'barber', true);
    """)


def downgrade() -> None:
    # Drop tables in reverse order
    op.execute("""
        DROP TABLE IF EXISTS booking_holds;
        DROP TABLE IF EXISTS email_outbox;
        DROP TABLE IF EXISTS audit_log;
        DROP TABLE IF EXISTS day_locks;
        DROP TABLE IF EXISTS waitlist;
        DROP TABLE IF EXISTS bookings;
        DROP TABLE IF EXISTS users;
        
        -- Drop enum types
        DROP TYPE IF EXISTS emailstatus;
        DROP TYPE IF EXISTS bookingstatus;
        DROP TYPE IF EXISTS roleenum;
    """)