"""add dedupe_key and booking_id to email_outbox

Revision ID: 003
Revises: 002
Create Date: 2025-09-11 23:20:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add new columns to email_outbox
    op.add_column('email_outbox', sa.Column('dedupe_key', sa.Text(), nullable=True))
    op.add_column('email_outbox', sa.Column('booking_id', sa.Integer(), nullable=True))
    
    # Create foreign key constraint
    op.create_foreign_key('fk_email_outbox_booking_id', 'email_outbox', 'bookings', ['booking_id'], ['id'])
    
    # Create indexes for performance
    op.create_index('ix_email_outbox_status_scheduled_at', 'email_outbox', ['status', 'scheduled_at'])
    op.create_index('ux_email_outbox_dedupe_key', 'email_outbox', ['dedupe_key'], unique=True, 
                   postgresql_where='dedupe_key IS NOT NULL')


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ux_email_outbox_dedupe_key', table_name='email_outbox')
    op.drop_index('ix_email_outbox_status_scheduled_at', table_name='email_outbox')
    
    # Drop foreign key
    op.drop_constraint('fk_email_outbox_booking_id', 'email_outbox', type_='foreignkey')
    
    # Drop columns
    op.drop_column('email_outbox', 'booking_id')
    op.drop_column('email_outbox', 'dedupe_key')
