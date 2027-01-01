"""Add the requested attempt number to verification tasks.

Revision ID: 0004_requested_attempt
Revises: 0003_verification_domain
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_requested_attempt"
down_revision = "0003_verification_domain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "verification_tasks",
        sa.Column("requested_attempt", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_check_constraint(
        "ck_verification_tasks_verification_requested_attempt_positive",
        "verification_tasks",
        "requested_attempt > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_verification_tasks_verification_requested_attempt_positive",
        "verification_tasks",
        type_="check",
    )
    op.drop_column("verification_tasks", "requested_attempt")
