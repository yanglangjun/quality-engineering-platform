"""Create QEP verification task, run, evidence and decision records.

Revision ID: 0003_verification_domain
Revises: 0002_requirements
Create Date: 2027-01-01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_verification_domain"
down_revision = "0002_requirements"
branch_labels = None
depends_on = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "verification_tasks",
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("requirement_id", sa.String(36), nullable=False),
        sa.Column("requirement_version", sa.Integer(), nullable=False),
        sa.Column("repository_url", sa.Text(), nullable=False),
        sa.Column("base_commit_sha", sa.String(40), nullable=False),
        sa.Column("target_commit_sha", sa.String(40), nullable=False),
        sa.Column("requirement_snapshot", JSONB, nullable=False),
        sa.Column("code_change", JSONB, nullable=False),
        sa.Column("task_sha256", sa.String(64), nullable=False),
        sa.Column("task_status", sa.String(24), server_default="queued", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("length(base_commit_sha) = 40", name="ck_verification_tasks_verification_base_sha_length"),
        sa.CheckConstraint("length(target_commit_sha) = 40", name="ck_verification_tasks_verification_target_sha_length"),
        sa.CheckConstraint("base_commit_sha <> target_commit_sha", name="ck_verification_tasks_verification_distinct_commits"),
        sa.CheckConstraint("length(task_sha256) = 64", name="ck_verification_tasks_verification_task_digest_length"),
        sa.CheckConstraint("task_status IN ('queued','claimed','prepared','running','completed','failed','blocked','cancelled')", name="ck_verification_tasks_verification_task_status"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.project_id"], name="fk_verification_tasks_project", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id", "requirement_id", "requirement_version"], ["requirement_versions.project_id", "requirement_versions.requirement_id", "requirement_versions.version"], name="fk_verification_tasks_requirement_version", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "task_id", name="pk_verification_tasks"),
        sa.UniqueConstraint("task_id", name="uq_verification_tasks_task_id"),
    )
    op.create_index("ix_verification_tasks_project_created", "verification_tasks", ["project_id", "created_at"])

    op.create_table(
        "verification_runs",
        sa.Column("run_id", sa.String(32), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("execution_status", sa.String(24), server_default="running", nullable=False),
        sa.Column("verdict", sa.String(32)),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("report", JSONB),
        sa.Column("agent_metadata", JSONB, server_default="{}", nullable=False),
        sa.CheckConstraint("attempt_number > 0", name="ck_verification_runs_verification_run_attempt_positive"),
        sa.CheckConstraint("execution_status IN ('running','completed','failed','timed_out','cancelled','error')", name="ck_verification_runs_verification_run_execution_status"),
        sa.CheckConstraint("verdict IS NULL OR verdict IN ('PASS','FAIL','BLOCKED','INCONCLUSIVE','NEEDS_HUMAN_REVIEW')", name="ck_verification_runs_verification_run_verdict"),
        sa.ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"], name="fk_verification_runs_task", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("run_id"),
        sa.UniqueConstraint("project_id", "task_id", "attempt_number", name="uq_verification_runs_attempt"),
    )

    op.create_table(
        "verification_task_events",
        sa.Column("event_id", sa.String(32), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("run_id", sa.String(32)),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details", JSONB, server_default="{}", nullable=False),
        sa.CheckConstraint("sequence > 0", name="ck_verification_task_events_verification_event_sequence_positive"),
        sa.CheckConstraint("status IN ('claimed','prepared','running','completed','failed','blocked','cancelled')", name="ck_verification_task_events_verification_event_status"),
        sa.ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"], name="fk_verification_task_events_task", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["verification_runs.run_id"], name="fk_verification_task_events_run", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("event_id"),
        sa.UniqueConstraint("project_id", "task_id", "run_id", "sequence", name="uq_verification_events_sequence"),
    )
    op.create_index("ix_verification_events_task_time", "verification_task_events", ["project_id", "task_id", "occurred_at"])

    op.create_table(
        "verification_reports",
        sa.Column("report_id", sa.String(32), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("run_id", sa.String(32), nullable=False),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("report", JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("verdict IN ('PASS','FAIL','BLOCKED','INCONCLUSIVE','NEEDS_HUMAN_REVIEW')", name="ck_verification_reports_verification_report_verdict"),
        sa.CheckConstraint("length(content_sha256) = 64", name="ck_verification_reports_verification_report_digest_length"),
        sa.ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"], name="fk_verification_reports_task", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["verification_runs.run_id"], name="fk_verification_reports_run", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("report_id"),
        sa.UniqueConstraint("run_id", name="uq_verification_reports_run"),
    )

    op.create_table(
        "verification_evidence",
        sa.Column("evidence_id", sa.String(32), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("run_id", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(48), nullable=False),
        sa.Column("locator", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64)),
        sa.Column("metadata", JSONB, server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"], name="fk_verification_evidence_task", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["verification_runs.run_id"], name="fk_verification_evidence_run", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("evidence_id"),
    )

    op.create_table(
        "human_decisions",
        sa.Column("decision_id", sa.String(32), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("report_id", sa.String(32), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("actor", sa.String(160), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("decision IN ('accepted','rejected','accepted_with_follow_up')", name="ck_human_decisions_human_decision_value"),
        sa.ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"], name="fk_human_decisions_task", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["report_id"], ["verification_reports.report_id"], name="fk_human_decisions_report", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("decision_id"),
    )

    op.create_table(
        "verification_dispatch_outbox",
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.CheckConstraint("status IN ('pending','delivered','failed')", name="ck_verification_dispatch_outbox_verification_outbox_status"),
        sa.CheckConstraint("attempts >= 0", name="ck_verification_dispatch_outbox_verification_outbox_attempts"),
        sa.ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"], name="fk_verification_dispatch_outbox_task", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("task_id"),
    )


def downgrade() -> None:
    op.drop_table("verification_dispatch_outbox")
    op.drop_table("human_decisions")
    op.drop_table("verification_evidence")
    op.drop_table("verification_reports")
    op.drop_index("ix_verification_events_task_time", table_name="verification_task_events")
    op.drop_table("verification_task_events")
    op.drop_table("verification_runs")
    op.drop_index("ix_verification_tasks_project_created", table_name="verification_tasks")
    op.drop_table("verification_tasks")
