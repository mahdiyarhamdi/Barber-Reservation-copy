"""fix_cancelled_by_field_to_string

Revision ID: 002
Revises: 001
Create Date: 2025-09-11 22:57:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Change cancelled_by from integer FK to string field."""
    # Drop the foreign key constraint first
    op.drop_constraint('bookings_cancelled_by_fkey', 'bookings', type_='foreignkey')
    
    # Change the column type from INTEGER to VARCHAR(32)
    op.alter_column('bookings', 'cancelled_by',
                   existing_type=sa.INTEGER(),
                   type_=sa.String(length=32),
                   existing_nullable=True)


def downgrade() -> None:
    """Revert cancelled_by back to integer FK."""
    # Change the column type back to INTEGER
    op.alter_column('bookings', 'cancelled_by',
                   existing_type=sa.String(length=32),
                   type_=sa.INTEGER(),
                   existing_nullable=True)
    
    # Recreate the foreign key constraint
    op.create_foreign_key('bookings_cancelled_by_fkey', 'bookings', 'users', ['cancelled_by'], ['id'])
