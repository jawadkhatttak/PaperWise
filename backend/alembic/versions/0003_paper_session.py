"""tell apart two papers of the same year and exam type

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('past_papers', sa.Column('session', sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column('past_papers', 'session')
