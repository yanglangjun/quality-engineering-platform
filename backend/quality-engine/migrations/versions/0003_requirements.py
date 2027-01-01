"""Create versioned requirements and immutable confirmation state.

Revision ID: 0003_requirements
Revises: 0002_p1_vertical_slice
Create Date: 2027-01-01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_requirements"
down_revision = "0002_p1_vertical_slice"
branch_labels = None
depends_on = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "requirements",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("requirement_id", sa.String(length=36), nullable=False),
        sa.Column("latest_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("latest_version > 0", name="ck_requirements_requirement_latest_version_positive"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.project_id"], name="fk_requirements_project_id_projects", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "requirement_id", name="pk_requirements"),
    )
    op.create_table(
        "requirement_versions",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("requirement_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("acceptance_criteria", JSONB, nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("version > 0", name="ck_requirement_versions_requirement_version_positive"),
        sa.CheckConstraint("status IN ('draft', 'confirmed')", name="ck_requirement_versions_requirement_version_status"),
        sa.CheckConstraint("length(content_sha256) = 64", name="ck_requirement_versions_requirement_content_digest_length"),
        sa.ForeignKeyConstraint(["project_id", "requirement_id"], ["requirements.project_id", "requirements.requirement_id"], name="fk_requirement_versions_requirement", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "requirement_id", "version", name="pk_requirement_versions"),
    )
    op.create_index("ix_requirement_versions_project_status", "requirement_versions",
                    ["project_id", "status", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_requirement_versions_project_status", table_name="requirement_versions")
    op.drop_table("requirement_versions")
    op.drop_table("requirements")
