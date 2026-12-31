"""Create the P1 PostgreSQL persistence vertical slice.

Revision ID: 0002_p1_vertical_slice
Revises: 0001_projects
Create Date: 2027-01-01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_p1_vertical_slice"
down_revision = "0001_projects"
branch_labels = None
depends_on = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "test_scenarios",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("scenario_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("api_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("schema_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("risk_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("requirement_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("revision_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("tags", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("evidence_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("source_analysis_id", sa.String(length=128), nullable=True),
        sa.Column("source_proposal_id", sa.String(length=128), nullable=True),
        sa.Column("source_diff_id", sa.String(length=128), nullable=True),
        sa.Column("source_context_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'retired')", name=op.f("ck_test_scenarios_scenario_status")),
        sa.CheckConstraint("version > 0", name=op.f("ck_test_scenarios_scenario_version_positive")),
        sa.ForeignKeyConstraint(["project_id"], ["projects.project_id"], name="fk_test_scenarios_project_id_projects", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "scenario_id", name="pk_test_scenarios"),
        sa.UniqueConstraint("project_id", "source_analysis_id", "source_proposal_id", name="uq_test_scenarios_source_proposal"),
    )
    op.create_index("ix_test_scenarios_project_status_updated", "test_scenarios", ["project_id", "status", "updated_at"], unique=False)

    op.create_table(
        "test_cases",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("scenario_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("priority", sa.String(length=16), server_default="normal", nullable=False),
        sa.Column("steps", JSONB, nullable=False),
        sa.Column("assertions", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("preconditions", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("test_data", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("api_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("schema_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("risk_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("requirement_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("revision_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("tags", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("evidence_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("source_analysis_id", sa.String(length=128), nullable=True),
        sa.Column("source_proposal_id", sa.String(length=128), nullable=True),
        sa.Column("source_diff_id", sa.String(length=128), nullable=True),
        sa.Column("source_context_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'retired')", name=op.f("ck_test_cases_case_status")),
        sa.CheckConstraint("priority IN ('low', 'normal', 'high', 'critical')", name=op.f("ck_test_cases_case_priority")),
        sa.CheckConstraint("CASE WHEN jsonb_typeof(steps) = 'array' THEN jsonb_array_length(steps) > 0 ELSE false END", name=op.f("ck_test_cases_case_steps_nonempty_array")),
        sa.CheckConstraint("jsonb_typeof(assertions) = 'array'", name=op.f("ck_test_cases_case_assertions_array")),
        sa.CheckConstraint("version > 0", name=op.f("ck_test_cases_case_version_positive")),
        sa.ForeignKeyConstraint(["project_id", "scenario_id"], ["test_scenarios.project_id", "test_scenarios.scenario_id"], name="fk_test_cases_project_scenario", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "case_id", name="pk_test_cases"),
    )
    op.create_index("ix_test_cases_project_scenario_status", "test_cases", ["project_id", "scenario_id", "status"], unique=False)

    op.create_table(
        "regression_plans",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=128), nullable=False),
        sa.Column("diff_id", sa.String(length=128), nullable=False),
        sa.Column("base_snapshot_id", sa.String(length=128), nullable=False),
        sa.Column("head_snapshot_id", sa.String(length=128), nullable=False),
        sa.Column("base_revision", sa.String(length=250), nullable=False),
        sa.Column("head_revision", sa.String(length=250), nullable=False),
        sa.Column("selection_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("changed_assets", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("impacted_assets", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("impacted_asset_keys", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("coverage_gaps", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("stale_reasons", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(length=128), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("status IN ('ready', 'stale', 'superseded')", name=op.f("ck_regression_plans_regression_plan_status")),
        sa.CheckConstraint("version > 0", name=op.f("ck_regression_plans_regression_plan_version_positive")),
        sa.ForeignKeyConstraint(["project_id"], ["projects.project_id"], name="fk_regression_plans_project_id_projects", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "plan_id", name="pk_regression_plans"),
        sa.UniqueConstraint("project_id", "request_fingerprint", name="uq_regression_plans_request_fingerprint"),
    )
    op.create_index("ix_regression_plans_project_status_created", "regression_plans", ["project_id", "status", "created_at"], unique=False)

    op.create_table(
        "regression_plan_items",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=128), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("case_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("case_fingerprint", sa.String(length=64), nullable=False),
        sa.CheckConstraint("position >= 0", name=op.f("ck_regression_plan_items_plan_item_position_nonnegative")),
        sa.ForeignKeyConstraint(["project_id", "case_id"], ["test_cases.project_id", "test_cases.case_id"], name="fk_regression_plan_items_case", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id", "plan_id"], ["regression_plans.project_id", "regression_plans.plan_id"], name="fk_regression_plan_items_plan", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "plan_id", "position", name="pk_regression_plan_items"),
        sa.UniqueConstraint("project_id", "plan_id", "case_id", name="uq_regression_plan_items_case"),
    )

    op.create_table(
        "execution_tasks",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=128), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="queued", nullable=False),
        sa.Column("operation", sa.String(length=48), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("snapshot_schema_version", sa.Integer(), nullable=False),
        sa.Column("snapshot_payload", JSONB, nullable=False),
        sa.Column("snapshot_digest", sa.String(length=64), nullable=False),
        sa.Column("current_attempt_number", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lease_epoch", sa.Integer(), server_default="0", nullable=False),
        sa.Column("worker_id", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("status IN ('queued', 'claimed', 'running', 'completed', 'failed', 'interrupted', 'needs_attention')", name=op.f("ck_execution_tasks_execution_task_status")),
        sa.CheckConstraint("current_attempt_number >= 0 AND lease_epoch >= 0", name=op.f("ck_execution_tasks_execution_task_counters_nonnegative")),
        sa.CheckConstraint("snapshot_schema_version > 0 AND version > 0", name=op.f("ck_execution_tasks_execution_task_versions_positive")),
        sa.CheckConstraint("operation IN ('start', 'retry')", name=op.f("ck_execution_tasks_execution_task_operation")),
        sa.ForeignKeyConstraint(["project_id", "plan_id"], ["regression_plans.project_id", "regression_plans.plan_id"], name="fk_execution_tasks_plan", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("task_id", name="pk_execution_tasks"),
        sa.UniqueConstraint("project_id", "plan_id", "actor", "operation", "idempotency_key", name="uq_execution_tasks_idempotency"),
        sa.UniqueConstraint("run_id", name="uq_execution_tasks_run_id"),
    )
    op.create_index("ix_execution_tasks_queue", "execution_tasks", ["status", "created_at"], unique=False, postgresql_where=sa.text("status = 'queued'"))
    op.create_index("ix_execution_tasks_lease", "execution_tasks", ["lease_expires_at"], unique=False, postgresql_where=sa.text("lease_expires_at IS NOT NULL"))

    op.create_table(
        "execution_task_attempts",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(length=128), nullable=False),
        sa.Column("lease_epoch", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=128), nullable=True),
        sa.Column("failure_detail", sa.Text(), nullable=True),
        sa.CheckConstraint("attempt_number > 0 AND lease_epoch > 0", name=op.f("ck_execution_task_attempts_execution_attempt_counters_positive")),
        sa.CheckConstraint("status IN ('claimed', 'running', 'completed', 'failed', 'expired', 'interrupted')", name=op.f("ck_execution_task_attempts_execution_attempt_status")),
        sa.ForeignKeyConstraint(["task_id"], ["execution_tasks.task_id"], name="fk_execution_task_attempts_task_id_execution_tasks", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("task_id", "attempt_number", name="pk_execution_task_attempts"),
        sa.UniqueConstraint("task_id", "lease_epoch", name="uq_execution_task_attempts_epoch"),
    )
    op.create_index("uq_execution_task_attempts_active", "execution_task_attempts", ["task_id"], unique=True, postgresql_where=sa.text("status IN ('claimed', 'running')"))

    op.create_table(
        "execution_task_events",
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor_type", sa.String(length=24), nullable=False),
        sa.Column("actor_id", sa.String(length=128), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=True),
        sa.Column("lease_epoch", sa.Integer(), nullable=True),
        sa.Column("payload", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.CheckConstraint("sequence_number > 0", name=op.f("ck_execution_task_events_execution_task_event_sequence_positive")),
        sa.CheckConstraint("(attempt_number IS NULL OR attempt_number > 0) AND (lease_epoch IS NULL OR lease_epoch > 0)", name=op.f("ck_execution_task_events_execution_task_event_attempt_positive")),
        sa.ForeignKeyConstraint(["task_id"], ["execution_tasks.task_id"], name="fk_execution_task_events_task_id_execution_tasks", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("event_id", name="pk_execution_task_events"),
        sa.UniqueConstraint("task_id", "sequence_number", name="uq_execution_task_events_sequence"),
    )
    op.create_index("ix_execution_task_events_task_sequence", "execution_task_events", ["task_id", "sequence_number"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_execution_task_events_task_sequence", table_name="execution_task_events")
    op.drop_table("execution_task_events")
    op.drop_index("uq_execution_task_attempts_active", table_name="execution_task_attempts")
    op.drop_table("execution_task_attempts")
    op.drop_index("ix_execution_tasks_lease", table_name="execution_tasks")
    op.drop_index("ix_execution_tasks_queue", table_name="execution_tasks")
    op.drop_table("execution_tasks")
    op.drop_table("regression_plan_items")
    op.drop_index("ix_regression_plans_project_status_created", table_name="regression_plans")
    op.drop_table("regression_plans")
    op.drop_index("ix_test_cases_project_scenario_status", table_name="test_cases")
    op.drop_table("test_cases")
    op.drop_index("ix_test_scenarios_project_status_updated", table_name="test_scenarios")
    op.drop_table("test_scenarios")
