"""Create the initial PostgreSQL Project Registry table.

Revision ID: 0001_projects
Revises:
Create Date: 2026-12-31
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_projects"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_path", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=50), nullable=True),
        sa.Column("framework", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=20), server_default="local", nullable=False),
        sa.Column("repository_url", sa.Text(), nullable=True),
        sa.Column("default_branch", sa.String(length=250), nullable=True),
        sa.Column("test_branch", sa.String(length=250), nullable=True),
        sa.PrimaryKeyConstraint("project_id", name="pk_projects"),
        sa.UniqueConstraint("source_path", name="uq_projects_source_path"),
    )
    op.create_index("ix_projects_created_at", "projects", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_projects_created_at", table_name="projects")
    op.drop_table("projects")
