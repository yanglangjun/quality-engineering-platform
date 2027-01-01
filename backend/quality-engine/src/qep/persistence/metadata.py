"""SQLAlchemy Core metadata for QEP's verification domain."""
from sqlalchemy import (
    CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    Integer, MetaData, PrimaryKeyConstraint, String, Table, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(naming_convention={
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
})

projects = Table(
    "projects", metadata,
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

requirements = Table(
    "requirements", metadata,
    Column("project_id", String(36), ForeignKey("projects.project_id", ondelete="RESTRICT"), primary_key=True),
    Column("requirement_id", String(36), primary_key=True),
    Column("latest_version", Integer, nullable=False, server_default="1"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("latest_version > 0", name="requirement_latest_version_positive"),
)

requirement_versions = Table(
    "requirement_versions", metadata,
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
    ForeignKeyConstraint(["project_id", "requirement_id"],
        ["requirements.project_id", "requirements.requirement_id"],
        name="fk_requirement_versions_requirement", ondelete="RESTRICT"),
    CheckConstraint("version > 0", name="requirement_version_positive"),
    CheckConstraint("status IN ('draft', 'confirmed')", name="requirement_version_status"),
    CheckConstraint("length(content_sha256) = 64", name="requirement_content_digest_length"),
)
Index("ix_requirement_versions_project_status", requirement_versions.c.project_id,
      requirement_versions.c.status, requirement_versions.c.created_at)

verification_tasks = Table(
    "verification_tasks", metadata,
    Column("project_id", String(36), nullable=False),
    Column("task_id", String(32), nullable=False),
    Column("requirement_id", String(36), nullable=False),
    Column("requirement_version", Integer, nullable=False),
    Column("repository_url", Text, nullable=False),
    Column("base_commit_sha", String(40), nullable=False),
    Column("target_commit_sha", String(40), nullable=False),
    Column("requirement_snapshot", JSONB, nullable=False),
    Column("code_change", JSONB, nullable=False),
    Column("task_sha256", String(64), nullable=False),
    Column("task_status", String(24), nullable=False, server_default="queued"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("dispatched_at", DateTime(timezone=True)),
    Column("requested_attempt", Integer, nullable=False, server_default="1"),
    PrimaryKeyConstraint("project_id", "task_id", name="pk_verification_tasks"),
    UniqueConstraint("task_id", name="uq_verification_tasks_task_id"),
    ForeignKeyConstraint(["project_id"], ["projects.project_id"], name="fk_verification_tasks_project", ondelete="RESTRICT"),
    ForeignKeyConstraint(["project_id", "requirement_id", "requirement_version"],
        ["requirement_versions.project_id", "requirement_versions.requirement_id", "requirement_versions.version"],
        name="fk_verification_tasks_requirement_version", ondelete="RESTRICT"),
    CheckConstraint("length(base_commit_sha) = 40", name="verification_base_sha_length"),
    CheckConstraint("length(target_commit_sha) = 40", name="verification_target_sha_length"),
    CheckConstraint("base_commit_sha <> target_commit_sha", name="verification_distinct_commits"),
    CheckConstraint("length(task_sha256) = 64", name="verification_task_digest_length"),
    CheckConstraint("requested_attempt > 0", name="verification_requested_attempt_positive"),
    CheckConstraint("task_status IN ('queued','claimed','prepared','running','completed','failed','blocked','cancelled')",
                    name="verification_task_status"),
)
Index("ix_verification_tasks_project_created", verification_tasks.c.project_id, verification_tasks.c.created_at)

verification_runs = Table(
    "verification_runs", metadata,
    Column("run_id", String(32), primary_key=True),
    Column("project_id", String(36), nullable=False),
    Column("task_id", String(32), nullable=False),
    Column("attempt_number", Integer, nullable=False),
    Column("execution_status", String(24), nullable=False, server_default="running"),
    Column("verdict", String(32)),
    Column("started_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("finished_at", DateTime(timezone=True)),
    Column("report", JSONB),
    Column("agent_metadata", JSONB, nullable=False, server_default="{}"),
    UniqueConstraint("project_id", "task_id", "attempt_number", name="uq_verification_runs_attempt"),
    ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"],
        name="fk_verification_runs_task", ondelete="RESTRICT"),
    CheckConstraint("attempt_number > 0", name="verification_run_attempt_positive"),
    CheckConstraint("execution_status IN ('running','completed','failed','timed_out','cancelled','error')",
                    name="verification_run_execution_status"),
    CheckConstraint("verdict IS NULL OR verdict IN ('PASS','FAIL','BLOCKED','INCONCLUSIVE','NEEDS_HUMAN_REVIEW')",
                    name="verification_run_verdict"),
)

verification_task_events = Table(
    "verification_task_events", metadata,
    Column("event_id", String(32), primary_key=True),
    Column("project_id", String(36), nullable=False),
    Column("task_id", String(32), nullable=False),
    Column("run_id", String(32)),
    Column("sequence", Integer, nullable=False),
    Column("status", String(24), nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=False),
    Column("details", JSONB, nullable=False, server_default="{}"),
    UniqueConstraint("project_id", "task_id", "run_id", "sequence", name="uq_verification_events_sequence"),
    ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"],
        name="fk_verification_events_task", ondelete="RESTRICT"),
    ForeignKeyConstraint(["run_id"], ["verification_runs.run_id"], name="fk_verification_events_run", ondelete="RESTRICT"),
    CheckConstraint("sequence > 0", name="verification_event_sequence_positive"),
    CheckConstraint("status IN ('claimed','prepared','running','completed','failed','blocked','cancelled')",
                    name="verification_event_status"),
)
Index("ix_verification_events_task_time", verification_task_events.c.project_id,
      verification_task_events.c.task_id, verification_task_events.c.occurred_at)

verification_reports = Table(
    "verification_reports", metadata,
    Column("report_id", String(32), primary_key=True),
    Column("project_id", String(36), nullable=False),
    Column("task_id", String(32), nullable=False),
    Column("run_id", String(32), nullable=False),
    Column("verdict", String(32), nullable=False),
    Column("content_sha256", String(64), nullable=False),
    Column("report", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("run_id", name="uq_verification_reports_run"),
    ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"],
        name="fk_verification_reports_task", ondelete="RESTRICT"),
    ForeignKeyConstraint(["run_id"], ["verification_runs.run_id"], name="fk_verification_reports_run", ondelete="RESTRICT"),
    CheckConstraint("verdict IN ('PASS','FAIL','BLOCKED','INCONCLUSIVE','NEEDS_HUMAN_REVIEW')",
                    name="verification_report_verdict"),
    CheckConstraint("length(content_sha256) = 64", name="verification_report_digest_length"),
)

verification_evidence = Table(
    "verification_evidence", metadata,
    Column("evidence_id", String(32), primary_key=True),
    Column("project_id", String(36), nullable=False),
    Column("task_id", String(32), nullable=False),
    Column("run_id", String(32), nullable=False),
    Column("kind", String(48), nullable=False),
    Column("locator", Text, nullable=False),
    Column("content_sha256", String(64)),
    Column("metadata", JSONB, nullable=False, server_default="{}"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"],
        name="fk_verification_evidence_task", ondelete="RESTRICT"),
    ForeignKeyConstraint(["run_id"], ["verification_runs.run_id"], name="fk_verification_evidence_run", ondelete="RESTRICT"),
)

human_decisions = Table(
    "human_decisions", metadata,
    Column("decision_id", String(32), primary_key=True),
    Column("project_id", String(36), nullable=False),
    Column("task_id", String(32), nullable=False),
    Column("report_id", String(32), nullable=False),
    Column("decision", String(32), nullable=False),
    Column("actor", String(160), nullable=False),
    Column("note", Text, nullable=False, server_default=""),
    Column("occurred_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"],
        name="fk_human_decisions_task", ondelete="RESTRICT"),
    ForeignKeyConstraint(["report_id"], ["verification_reports.report_id"], name="fk_human_decisions_report", ondelete="RESTRICT"),
    CheckConstraint("decision IN ('accepted','rejected','accepted_with_follow_up')", name="human_decision_value"),
)

verification_dispatch_outbox = Table(
    "verification_dispatch_outbox", metadata,
    Column("task_id", String(32), primary_key=True),
    Column("project_id", String(36), nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("status", String(24), nullable=False, server_default="pending"),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("delivered_at", DateTime(timezone=True)),
    Column("last_error", Text),
    ForeignKeyConstraint(["project_id", "task_id"], ["verification_tasks.project_id", "verification_tasks.task_id"],
        name="fk_verification_outbox_task", ondelete="RESTRICT"),
    CheckConstraint("status IN ('pending','delivered','failed')", name="verification_outbox_status"),
    CheckConstraint("attempts >= 0", name="verification_outbox_attempts"),
)
