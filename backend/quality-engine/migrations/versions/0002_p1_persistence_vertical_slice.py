"""QEP domain baseline marker.

Revision ID: 0002_p1_vertical_slice
Revises: 0001_create_projects
"""
revision = "0002_p1_vertical_slice"
down_revision = "0001_create_projects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The verification domain is installed by the current versioned migrations.
    pass


def downgrade() -> None:
    pass
