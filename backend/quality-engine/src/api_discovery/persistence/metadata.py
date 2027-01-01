"""SQLAlchemy Core metadata for QEP's relational schema."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

projects = Table(
    "projects",
    metadata,
    Column("project_id", String(36), primary_key=True),
    Column("name", String(120), nullable=False),
    Column("source_path", Text, nullable=False),
    Column("language", String(50)),
    Column("framework", String(100)),
    Column("notes", Text, nullable=False, server_default=""),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("source_type", String(20), nullable=False, server_default="local"),
    Column("repository_url", Text),
    Column("default_branch", String(250)),
    Column("test_branch", String(250)),
    UniqueConstraint("source_path", name="uq_projects_source_path"),
)

Index("ix_projects_created_at", projects.c.created_at)

test_scenarios = Table(
    "test_scenarios",
    metadata,
    Column("project_id", String(36), ForeignKey("projects.project_id", ondelete="RESTRICT"), primary_key=True),
    Column("scenario_id", String(128), primary_key=True),
    Column("name", String(240), nullable=False),
    Column("objective", Text, nullable=False),
    Column("description", Text),
    Column("status", String(24), nullable=False, server_default="draft"),
    Column("api_refs", JSONB, nullable=False, server_default="[]"),
    Column("schema_refs", JSONB, nullable=False, server_default="[]"),
    Column("risk_refs", JSONB, nullable=False, server_default="[]"),
    Column("requirement_refs", JSONB, nullable=False, server_default="[]"),
    Column("revision_refs", JSONB, nullable=False, server_default="[]"),
    Column("tags", JSONB, nullable=False, server_default="[]"),
    Column("evidence_refs", JSONB, nullable=False, server_default="[]"),
    Column("source_analysis_id", String(128)),
    Column("source_proposal_id", String(128)),
    Column("source_diff_id", String(128)),
    Column("source_context_fingerprint", String(64)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("version", Integer, nullable=False, server_default="1"),
    UniqueConstraint("project_id", "source_analysis_id", "source_proposal_id", name="uq_test_scenarios_source_proposal"),
    CheckConstraint("status IN ('draft', 'in_review', 'approved', 'retired')", name="scenario_status"),
    CheckConstraint("version > 0", name="scenario_version_positive"),
)

Index("ix_test_scenarios_project_status_updated", test_scenarios.c.project_id, test_scenarios.c.status, test_scenarios.c.updated_at)

test_cases = Table(
    "test_cases",
    metadata,
    Column("project_id", String(36), primary_key=True),
    Column("case_id", String(128), primary_key=True),
    Column("scenario_id", String(128), nullable=False),
    Column("name", String(240), nullable=False),
    Column("objective", Text, nullable=False),
    Column("description", Text),
    Column("status", String(24), nullable=False, server_default="draft"),
    Column("priority", String(16), nullable=False, server_default="normal"),
    Column("steps", JSONB, nullable=False),
    Column("assertions", JSONB, nullable=False, server_default="[]"),
    Column("preconditions", JSONB, nullable=False, server_default="[]"),
    Column("test_data", JSONB, nullable=False, server_default="{}"),
    Column("api_refs", JSONB, nullable=False, server_default="[]"),
    Column("schema_refs", JSONB, nullable=False, server_default="[]"),
    Column("risk_refs", JSONB, nullable=False, server_default="[]"),
    Column("requirement_refs", JSONB, nullable=False, server_default="[]"),
    Column("revision_refs", JSONB, nullable=False, server_default="[]"),
    Column("tags", JSONB, nullable=False, server_default="[]"),
    Column("evidence_refs", JSONB, nullable=False, server_default="[]"),
    Column("source_analysis_id", String(128)),
    Column("source_proposal_id", String(128)),
    Column("source_diff_id", String(128)),
    Column("source_context_fingerprint", String(64)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("version", Integer, nullable=False, server_default="1"),
    ForeignKeyConstraint(
        ["project_id", "scenario_id"],
        ["test_scenarios.project_id", "test_scenarios.scenario_id"],
        name="fk_test_cases_project_scenario",
        ondelete="RESTRICT",
    ),
    CheckConstraint("status IN ('draft', 'in_review', 'approved', 'retired')", name="case_status"),
    CheckConstraint("priority IN ('low', 'normal', 'high', 'critical')", name="case_priority"),
    CheckConstraint("CASE WHEN jsonb_typeof(steps) = 'array' THEN jsonb_array_length(steps) > 0 ELSE false END", name="case_steps_nonempty_array"),
    CheckConstraint("jsonb_typeof(assertions) = 'array'", name="case_assertions_array"),
    CheckConstraint("version > 0", name="case_version_positive"),
)

Index("ix_test_cases_project_scenario_status", test_cases.c.project_id, test_cases.c.scenario_id, test_cases.c.status)

regression_plans = Table(
    "regression_plans",
    metadata,
    Column("project_id", String(36), ForeignKey("projects.project_id", ondelete="RESTRICT"), primary_key=True),
    Column("plan_id", String(128), primary_key=True),
    Column("diff_id", String(128), nullable=False),
    Column("base_snapshot_id", String(128), nullable=False),
    Column("head_snapshot_id", String(128), nullable=False),
    Column("base_revision", String(250), nullable=False),
    Column("head_revision", String(250), nullable=False),
    Column("selection_fingerprint", String(64), nullable=False),
    Column("request_fingerprint", String(64), nullable=False),
    Column("changed_assets", JSONB, nullable=False, server_default="{}"),
    Column("impacted_assets", JSONB, nullable=False, server_default="{}"),
    Column("impacted_asset_keys", JSONB, nullable=False, server_default="[]"),
    Column("coverage_gaps", JSONB, nullable=False, server_default="[]"),
    Column("status", String(24), nullable=False),
    Column("stale_reasons", JSONB, nullable=False, server_default="[]"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("created_by", String(128), nullable=False),
    Column("note", Text, nullable=False, server_default=""),
    Column("version", Integer, nullable=False, server_default="1"),
    UniqueConstraint("project_id", "request_fingerprint", name="uq_regression_plans_request_fingerprint"),
    CheckConstraint("status IN ('ready', 'stale', 'superseded')", name="regression_plan_status"),
    CheckConstraint("version > 0", name="regression_plan_version_positive"),
)

Index("ix_regression_plans_project_status_created", regression_plans.c.project_id, regression_plans.c.status, regression_plans.c.created_at)

regression_plan_items = Table(
    "regression_plan_items",
    metadata,
    Column("project_id", String(36), nullable=False),
    Column("plan_id", String(128), nullable=False),
    Column("position", Integer, nullable=False),
    Column("case_id", String(128), nullable=False),
    Column("case_updated_at", DateTime(timezone=True), nullable=False),
    Column("case_fingerprint", String(64), nullable=False),
    PrimaryKeyConstraint("project_id", "plan_id", "position", name="pk_regression_plan_items"),
    UniqueConstraint("project_id", "plan_id", "case_id", name="uq_regression_plan_items_case"),
    ForeignKeyConstraint(
        ["project_id", "plan_id"],
        ["regression_plans.project_id", "regression_plans.plan_id"],
        name="fk_regression_plan_items_plan",
        ondelete="RESTRICT",
    ),
    ForeignKeyConstraint(
        ["project_id", "case_id"],
        ["test_cases.project_id", "test_cases.case_id"],
        name="fk_regression_plan_items_case",
        ondelete="RESTRICT",
    ),
    CheckConstraint("position >= 0", name="plan_item_position_nonnegative"),
)

execution_tasks = Table(
    "execution_tasks",
    metadata,
    Column("task_id", String(36), primary_key=True),
    Column("project_id", String(36), nullable=False),
    Column("plan_id", String(128), nullable=False),
    Column("run_id", String(36), nullable=False),
    Column("status", String(24), nullable=False, server_default="queued"),
    Column("operation", String(48), nullable=False),
    Column("actor", String(128), nullable=False),
    Column("idempotency_key", String(255), nullable=False),
    Column("request_fingerprint", String(64), nullable=False),
    Column("snapshot_schema_version", Integer, nullable=False),
    Column("snapshot_payload", JSONB, nullable=False),
    Column("snapshot_digest", String(64), nullable=False),
    Column("current_attempt_number", Integer, nullable=False, server_default="0"),
    Column("lease_epoch", Integer, nullable=False, server_default="0"),
    Column("worker_id", String(128)),
    Column("lease_expires_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("version", Integer, nullable=False, server_default="1"),
    ForeignKeyConstraint(
        ["project_id", "plan_id"],
        ["regression_plans.project_id", "regression_plans.plan_id"],
        name="fk_execution_tasks_plan",
        ondelete="RESTRICT",
    ),
    UniqueConstraint("run_id", name="uq_execution_tasks_run_id"),
    UniqueConstraint("project_id", "plan_id", "actor", "operation", "idempotency_key", name="uq_execution_tasks_idempotency"),
    CheckConstraint("status IN ('queued', 'claimed', 'running', 'completed', 'failed', 'interrupted', 'needs_attention')", name="execution_task_status"),
    CheckConstraint("current_attempt_number >= 0 AND lease_epoch >= 0", name="execution_task_counters_nonnegative"),
    CheckConstraint("snapshot_schema_version > 0 AND version > 0", name="execution_task_versions_positive"),
    CheckConstraint("operation IN ('start', 'retry')", name="execution_task_operation"),
)

Index("ix_execution_tasks_queue", execution_tasks.c.status, execution_tasks.c.created_at, postgresql_where=execution_tasks.c.status == "queued")
Index("ix_execution_tasks_lease", execution_tasks.c.lease_expires_at, postgresql_where=execution_tasks.c.lease_expires_at.is_not(None))

execution_task_attempts = Table(
    "execution_task_attempts",
    metadata,
    Column("task_id", String(36), ForeignKey("execution_tasks.task_id", ondelete="RESTRICT"), primary_key=True),
    Column("attempt_number", Integer, primary_key=True),
    Column("worker_id", String(128), nullable=False),
    Column("lease_epoch", Integer, nullable=False),
    Column("status", String(24), nullable=False),
    Column("claimed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("last_heartbeat_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("lease_expires_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True)),
    Column("failure_code", String(128)),
    Column("failure_detail", Text),
    UniqueConstraint("task_id", "lease_epoch", name="uq_execution_task_attempts_epoch"),
    CheckConstraint("attempt_number > 0 AND lease_epoch > 0", name="execution_attempt_counters_positive"),
    CheckConstraint("status IN ('claimed', 'running', 'completed', 'failed', 'expired', 'interrupted')", name="execution_attempt_status"),
)

Index(
    "uq_execution_task_attempts_active",
    execution_task_attempts.c.task_id,
    unique=True,
    postgresql_where=execution_task_attempts.c.status.in_(["claimed", "running"]),
)

execution_task_events = Table(
    "execution_task_events",
    metadata,
    Column("event_id", String(36), primary_key=True),
    Column("task_id", String(36), ForeignKey("execution_tasks.task_id", ondelete="RESTRICT"), nullable=False),
    Column("sequence_number", Integer, nullable=False),
    Column("event_type", String(64), nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("actor_type", String(24), nullable=False),
    Column("actor_id", String(128), nullable=False),
    Column("attempt_number", Integer),
    Column("lease_epoch", Integer),
    Column("payload", JSONB, nullable=False, server_default="{}"),
    UniqueConstraint("task_id", "sequence_number", name="uq_execution_task_events_sequence"),
    CheckConstraint("sequence_number > 0", name="execution_task_event_sequence_positive"),
    CheckConstraint("(attempt_number IS NULL OR attempt_number > 0) AND (lease_epoch IS NULL OR lease_epoch > 0)", name="execution_task_event_attempt_positive"),
)

Index("ix_execution_task_events_task_sequence", execution_task_events.c.task_id, execution_task_events.c.sequence_number)


requirements = Table(
    "requirements",
    metadata,
    Column("project_id", String(36), ForeignKey("projects.project_id", ondelete="RESTRICT"), primary_key=True),
    Column("requirement_id", String(36), primary_key=True),
    Column("latest_version", Integer, nullable=False, server_default="1"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("latest_version > 0", name="requirement_latest_version_positive"),
)

requirement_versions = Table(
    "requirement_versions",
    metadata,
    Column("project_id", String(36), nullable=False),
    Column("requirement_id", String(36), nullable=False),
    Column("version", Integer, nullable=False),
    Column("title", String(240), nullable=False),
    Column("description", Text, nullable=False, server_default=""),
    Column("acceptance_criteria", JSONB, nullable=False),
    Column("content_sha256", String(64), nullable=False),
    Column("status", String(24), nullable=False, server_default="draft"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("confirmed_at", DateTime(timezone=True)),
    PrimaryKeyConstraint("project_id", "requirement_id", "version", name="pk_requirement_versions"),
    ForeignKeyConstraint(
        ["project_id", "requirement_id"],
        ["requirements.project_id", "requirements.requirement_id"],
        name="fk_requirement_versions_requirement",
        ondelete="RESTRICT",
    ),
    CheckConstraint("version > 0", name="requirement_version_positive"),
    CheckConstraint("status IN ('draft', 'confirmed')", name="requirement_version_status"),
    CheckConstraint("length(content_sha256) = 64", name="requirement_content_digest_length"),
)

Index("ix_requirement_versions_project_status", requirement_versions.c.project_id,
      requirement_versions.c.status, requirement_versions.c.created_at)
