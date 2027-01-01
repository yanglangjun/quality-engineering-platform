"""Dependency-free local HTTP server for the project workspace."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from dataclasses import asdict
import json
import math
import mimetypes
import os
from pathlib import Path
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4
import re
from urllib.parse import parse_qs, quote, unquote, urlparse

from api_discovery.ai_analysis import AnalysisError, AnalysisNotFoundError, RiskAnalysisService
from api_discovery.persistence import check_database, create_database_engine
from api_discovery.requirements import RequirementError, RequirementNotFoundError, RequirementService
from api_discovery.verification.code_change import CodeChangeError, build_code_change
from sqlalchemy import inspect
from api_discovery.projects import (
    LANGUAGE_FRAMEWORKS, LANGUAGE_LABELS, ProjectError, ProjectNotFoundError, ProjectRegistry,
)
from api_discovery.test_assets import (TestAssetConflictError, TestAssetNotFoundError, TestAssetService, TestAssetServiceError, RegressionSelectionError, RegressionSelectionService, RegressionPlanError, RegressionPlanNotFoundError, RegressionPlanService)
from api_discovery.verification import (
    JsonExecutionTaskRepository, ExecutionTaskNotFound, ExecutionTaskError,
    ExecutionTaskConflict, DurableRegressionExecutionService, JsonVerificationRepository,
    JsonVerificationTaskRepository, VerificationRecordNotFoundError, VerificationRecordConflictError,
    VerificationRunService,
)
from api_discovery.verification.models import record_to_dict
from api_discovery.execution import (
    DockerExecutionConfig, DockerExecutorRecoveryAdapter, ExecutionResourceRegistry,
)
from api_discovery.quality_assets import (
    QualityAssetError,
    QualityAssetNotFoundError,
    QualityAssetService,
)

STATIC = Path(__file__).with_name("static")
ID_PATTERN = re.compile(r"^[0-9a-f-]{36}$")
_TASK_ID = re.compile(r"^[a-f0-9]{32}$")
_TASK_EVENT_STATUSES = {"claimed", "prepared", "running", "completed", "failed", "blocked", "cancelled"}
_TASK_STATUS_DIRS = ("", "processing", "ready", "running", "completed", "failed", "blocked", "cancelled")
_TASK_VERDICTS = {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE", "NEEDS_HUMAN_REVIEW"}


class TaskInboxConfigurationError(ValueError):
    pass


class TaskRecordCorruptError(ValueError):
    pass


class RequestTooLargeError(ValueError):
    pass


def collaboration_inbox_path(registry):
    configured = os.environ.get("QE_COLLABORATION_TASK_INBOX")
    if configured is not None:
        if not configured.strip():
            raise TaskInboxConfigurationError("QE_COLLABORATION_TASK_INBOX must not be empty")
        candidate = Path(configured).expanduser()
        if not candidate.is_absolute():
            raise TaskInboxConfigurationError("QE_COLLABORATION_TASK_INBOX must be an absolute path")
    else:
        candidate = Path(registry.database).expanduser().parent / "collaboration-tasks" / "inbox"
    return candidate.resolve(strict=False)


def read_task_events(inbox, task_id):
    path = Path(inbox) / "events" / (task_id + ".jsonl")
    if not path.exists():
        return []
    events = []
    sequences = {}
    event_ids = set()
    try:
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise TaskRecordCorruptError(f"event line {line_number} must be a JSON object")
            run_id = value.get("run_id")
            sequence = value.get("sequence")
            if (type(value.get("schema_version")) is not int or value["schema_version"] != 2
                    or value.get("task_id") != task_id
                    or not isinstance(value.get("event_id"), str)
                    or not _TASK_ID.fullmatch(value["event_id"])
                    or value["event_id"] in event_ids
                    or not isinstance(run_id, str) or not _TASK_ID.fullmatch(run_id)
                    or type(sequence) is not int or sequence < 1
                    or sequence != sequences.get(run_id, 0) + 1
                    or value.get("status") not in _TASK_EVENT_STATUSES
                    or not isinstance(value.get("occurred_at"), str)
                    or not isinstance(value.get("details"), dict)):
                raise TaskRecordCorruptError(f"event line {line_number} violates the run-scoped event contract")
            try:
                datetime.fromisoformat(value["occurred_at"].replace("Z", "+00:00"))
            except ValueError as exc:
                raise TaskRecordCorruptError(f"event line {line_number} has an invalid occurred_at") from exc
            event_ids.add(value["event_id"])
            sequences[run_id] = sequence
            events.append(value)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TaskRecordCorruptError("The task event stream could not be read or decoded") from exc
    return events


def validate_task_report_matches_snapshot(report, task):
    if report is None or task is None:
        return
    for field in ("task_id", "project_id", "repository_url", "base_commit_sha", "target_commit_sha", "task_sha256"):
        if report.get(field) != task.get(field):
            raise TaskRecordCorruptError("The published report does not match the immutable task " + field)
    if not isinstance(report.get("run_id"), str) or not _TASK_ID.fullmatch(report["run_id"]):
        raise TaskRecordCorruptError("The published report has an invalid run_id")
    if report.get("requirement_snapshot_sha256") != task["requirement_snapshot"].get("content_sha256"):
        raise TaskRecordCorruptError("The report requirement snapshot digest does not match the task")
    if report.get("diff_sha256") != task["code_change"].get("diff_sha256"):
        raise TaskRecordCorruptError("The report Diff digest does not match the task")


def read_task_reports(inbox, task_id):
    directory = Path(inbox) / "reports" / task_id
    if not directory.exists():
        return {}
    if directory.is_symlink() or not directory.is_dir():
        raise TaskRecordCorruptError("The task report directory is not a regular directory")
    reports = {}
    try:
        for path in directory.glob("*.json"):
            if path.is_symlink() or not path.is_file() or not _TASK_ID.fullmatch(path.stem):
                raise TaskRecordCorruptError("The task report directory contains an invalid report entry")
            report = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(report, dict) or report.get("task_id") != task_id
                    or report.get("run_id") != path.stem
                    or not isinstance(report.get("test_verdict", report.get("verdict")), str)
                    or report.get("test_verdict", report.get("verdict")) not in _TASK_VERDICTS
                    or not isinstance(report.get("execution_status"), str)
                    or not isinstance(report.get("summary"), str)
                    or not isinstance(report.get("findings"), list)
                    or not isinstance(report.get("evidence"), list)
                    or not isinstance(report.get("agent"), dict)):
                raise TaskRecordCorruptError("A run report violates the supported report contract")
            diagnostics = report.get("agent_diagnostics")
            raw_output = report.get("raw_output")
            if diagnostics is not None and not isinstance(diagnostics, dict):
                raise TaskRecordCorruptError("The report agent_diagnostics field must be an object")
            if raw_output is not None and (not isinstance(raw_output, str) or len(raw_output) > 50000):
                raise TaskRecordCorruptError("The report raw_output field exceeds the supported contract")
            if diagnostics is not None:
                if (diagnostics.get("schema_version") != 1
                        or not isinstance(diagnostics.get("stage"), str)
                        or diagnostics.get("status") not in {"valid", "invalid", "error"}):
                    raise TaskRecordCorruptError("The report agent_diagnostics violates the supported diagnostic schema")
                for field in ("error_code", "error_type", "error_message", "output_sha256", "output_excerpt"):
                    value = diagnostics.get(field)
                    if value is not None and not isinstance(value, str):
                        raise TaskRecordCorruptError("The report agent_diagnostics contains an invalid " + field)
                if isinstance(diagnostics.get("output_excerpt"), str) and len(diagnostics["output_excerpt"]) > 12000:
                    raise TaskRecordCorruptError("The report diagnostic excerpt exceeds 12000 characters")
            reports[path.stem] = report
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TaskRecordCorruptError("The run report could not be read or decoded") from exc
    return reports


def read_task_report(inbox, task_id):
    events = read_task_events(inbox, task_id)
    if not events:
        return None
    latest_run_id = events[-1]["run_id"]
    return read_task_reports(inbox, task_id).get(latest_run_id)

def read_task_snapshot(inbox, task_id):
    matches = [Path(inbox) / folder / (task_id + ".json") for folder in _TASK_STATUS_DIRS]
    matches = [path for path in matches if path.is_file()]
    if not matches:
        return None
    if len(matches) != 1:
        raise TaskRecordCorruptError("The task snapshot exists in multiple lifecycle directories")
    try:
        task = json.loads(matches[0].read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TaskRecordCorruptError("The immutable task snapshot could not be read or decoded") from exc
    required = {"schema_version", "task_id", "project_id", "created_at", "repository_url", "base_commit_sha", "target_commit_sha", "requirement_snapshot", "code_change", "task_sha256", "status"}
    if (not isinstance(task, dict) or set(task) != required or type(task.get("schema_version")) is not int
            or task["schema_version"] != 2 or task.get("task_id") != task_id or task.get("status") != "queued"
            or not isinstance(task.get("project_id"), str) or not task["project_id"].strip()
            or not re.fullmatch(r"[0-9a-f]{40}", str(task.get("base_commit_sha", "")))
            or not re.fullmatch(r"[0-9a-f]{40}", str(task.get("target_commit_sha", "")))
            or task.get("base_commit_sha") == task.get("target_commit_sha")
            or not isinstance(task.get("requirement_snapshot"), dict) or not isinstance(task.get("code_change"), dict)):
        raise TaskRecordCorruptError("The immutable verification task violates the task contract")
    try:
        datetime.fromisoformat(task["created_at"].replace("Z", "+00:00"))
        validate_task_repository_url(task["repository_url"])
        requirement = task["requirement_snapshot"]
        requirement_fields = {"requirement_id", "version", "title", "description", "acceptance_criteria", "content_sha256"}
        if set(requirement) != requirement_fields:
            raise ValueError("requirement snapshot fields are invalid")
        requirement_content = {key: requirement[key] for key in requirement_fields - {"content_sha256"}}
        requirement_digest = sha256(json.dumps(requirement_content, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        if requirement.get("content_sha256") != requirement_digest:
            raise ValueError("requirement snapshot digest mismatch")
        change = task["code_change"]
        if set(change) != {"diff_format", "diff", "diff_sha256", "changed_files"} or change.get("diff_format") != "git-unified-diff":
            raise ValueError("code change fields are invalid")
        if not isinstance(change.get("diff"), str) or not change["diff"].strip():
            raise ValueError("Diff content is empty")
        if sha256(change["diff"].encode("utf-8")).hexdigest() != change.get("diff_sha256"):
            raise ValueError("Diff digest mismatch")
        unsigned = dict(task)
        supplied_digest = unsigned.pop("task_sha256")
        task_digest = sha256(json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        if supplied_digest != task_digest:
            raise ValueError("task content digest mismatch")
    except (ValueError, TypeError, KeyError) as exc:
        raise TaskRecordCorruptError("The immutable verification task contains invalid snapshots") from exc
    return task

def canonical_repository_url(value):
    parsed = urlparse(str(value or ""))
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        return None
    parts = parsed.path.strip("/").split("/")
    if len(parts) != 2:
        return None
    return ("https://github.com/" + parts[0].casefold() + "/" +
            re.sub(r"[.]git$", "", parts[1], flags=re.IGNORECASE).casefold())


def resolve_project_for_repository(registry, repository_url):
    canonical = canonical_repository_url(repository_url)
    if canonical is None:
        return None
    matches = [item["id"] for item in registry.list()
               if canonical_repository_url(item.get("repository_url")) == canonical]
    return matches[0] if len(matches) == 1 else None


def verification_task_payload(record):
    value = asdict(record)
    value["created_at"] = record.created_at.isoformat()
    value["updated_at"] = record.updated_at.isoformat()
    value["human_decision"] = record.human_decision
    return value

def sync_project_task_records(registry, project_id, repository, record_store):
    warnings = []
    expected = canonical_repository_url(repository)
    if expected is None:
        return warnings
    try:
        inbox = collaboration_inbox_path(registry)
        if not inbox.is_dir():
            return warnings
        task_ids = set()
        for folder in _TASK_STATUS_DIRS:
            directory = inbox / folder
            if directory.is_dir():
                task_ids.update(path.stem for path in directory.glob("*.json") if _TASK_ID.fullmatch(path.stem))
        for task_id in sorted(task_ids):
            try:
                task = read_task_snapshot(inbox, task_id)
                if task is None or canonical_repository_url(task["repository_url"]) != expected:
                    continue
                events = read_task_events(inbox, task_id)
                report = read_task_report(inbox, task_id)
                validate_task_report_matches_snapshot(report, task)
                record_store.sync_task(task, events, report, project_id=project_id)
            except (TaskRecordCorruptError, VerificationRecordConflictError, OSError, ValueError) as exc:
                warnings.append({"task_id": task_id, "message": str(exc)})
    except (TaskInboxConfigurationError, OSError) as exc:
        warnings.append({"message": str(exc)})
    return warnings




def validate_task_repository_url(repository_url):
    parsed = urlparse(repository_url)
    segments = parsed.path.strip("/").split("/")
    if (parsed.scheme != "https" or parsed.netloc.lower() != "github.com"
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or len(segments) != 2 or any(segment in {"", ".", ".."} for segment in segments)
            or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", segment) for segment in segments)
            or segments[0].startswith(".") or segments[1].startswith(".")):
        raise ProjectError("Repository must be a credential-free GitHub HTTPS repository URL")
    return repository_url


def validate_task_branch(branch):
    invalid = (not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,249}", branch)
               or ".." in branch or "//" in branch or "@{" in branch
               or branch.endswith(("/", ".", ".lock")) or branch.startswith("-")
               or any(part.startswith(".") or part.endswith((".", ".lock")) for part in branch.split("/"))
               or any(char in branch for char in " ~^:?*[\\\\"))
    if invalid:
        raise ProjectError("Branch name is invalid")
    return branch


def create_handler(registry, quality_assets=None, risk_analysis=None):
    assets = quality_assets or QualityAssetService(
        registry, Path(os.environ.get("QE_QUALITY_ASSET_ROOT", registry.database.parent / "quality-assets"))
    )
    analysis_root = Path(os.environ.get("QE_AI_ANALYSIS_ROOT", registry.database.parent / "ai-analyses"))
    analyses = risk_analysis or RiskAnalysisService(registry, assets.storage_root, analysis_root)
    test_asset_root = Path(os.environ.get("QE_TEST_ASSET_ROOT", registry.database.parent / "test-assets"))
    test_assets = TestAssetService(registry, test_asset_root, analysis_root)
    regression = RegressionSelectionService(registry, assets.storage_root, test_asset_root, analysis_root)
    plan_root = Path(os.environ.get("QE_REGRESSION_PLAN_ROOT", registry.database.parent / "regression-plans"))
    regression_plans = RegressionPlanService(registry, regression, test_asset_root, plan_root)
    execution_task_root = Path(os.environ.get("QE_EXECUTION_TASK_ROOT", registry.database.parent / "execution-tasks"))
    execution_tasks = JsonExecutionTaskRepository(execution_task_root)
    verification_record_root = Path(os.environ.get("QE_VERIFICATION_RECORD_ROOT", registry.database.parent / "verification-records"))
    verification_tasks = JsonVerificationTaskRepository(verification_record_root)
    requirements = RequirementService(registry.engine) if getattr(registry, "engine", None) is not None else None
    verification_records = JsonVerificationRepository(verification_record_root)
    verification_artifact_root = Path(os.environ.get(
        "QE_VERIFICATION_ARTIFACT_ROOT",
        Path(os.environ.get("QE_VERIFICATION_ROOT", registry.database.parent / "verification")) / "artifacts",
    )).expanduser()

    def build_operator_resolution_service(project_id):
        operator_token = os.environ.get("QE_OPERATOR_TOKEN")
        docker_image = os.environ.get("QE_DOCKER_IMAGE")
        if (not operator_token or not operator_token.isascii() or not docker_image):
            raise RuntimeError(
                "Operator resolution requires an ASCII QE_OPERATOR_TOKEN and QE_DOCKER_IMAGE"
            )
        project = registry.get(project_id)
        workspace_root = Path(project["path"]).expanduser().resolve(strict=True)
        resource_root = Path(os.environ.get(
            "QE_EXECUTION_RESOURCE_ROOT", registry.database.parent / "executor-resources"
        )).expanduser().resolve()
        task_root = execution_task_root.expanduser().resolve()
        verification_root = Path(os.environ.get(
            "QE_VERIFICATION_ROOT", registry.database.parent / "verification"
        )).expanduser().resolve()
        records_root = Path(os.environ.get(
            "QE_VERIFICATION_RECORD_ROOT", registry.database.parent / "verification-records"
        )).expanduser().resolve()
        for label, storage_root in (
            ("executor resource ledger", resource_root),
            ("execution task store", task_root),
            ("verification records", records_root),
            ("verification runtime", verification_root),
        ):
            if storage_root == workspace_root or workspace_root in storage_root.parents:
                raise RuntimeError(f"{label} must be outside the mounted project workspace")
        allowed_docker_env = {
            name: os.environ[name]
            for name in (
                "PATH", "HOME", "DOCKER_CONFIG", "DOCKER_CONTEXT", "DOCKER_HOST",
                "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH",
            )
            if name in os.environ
        }
        try:
            docker_config = DockerExecutionConfig(
                image=docker_image,
                workspace_root=str(workspace_root),
                docker_executable=os.environ.get("QE_DOCKER_EXECUTABLE", "docker"),
                docker_environment=allowed_docker_env,
            )
            recovery_adapter = DockerExecutorRecoveryAdapter(
                docker_config, ExecutionResourceRegistry(resource_root)
            )
            timeout_seconds = float(os.environ.get(
                "QE_EXECUTOR_RECOVERY_TIMEOUT_SECONDS", "15"
            ))
            if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
                raise ValueError("executor recovery timeout must be finite and positive")
        except Exception as exc:
            raise RuntimeError("Configured Docker recovery environment is invalid") from exc
        return DurableRegressionExecutionService(
            plans=regression_plans,
            verification_runs=None,
            verification_records=JsonVerificationRepository(records_root),
            policy=None,
            task_root=task_root,
            verification_root=verification_root,
            operator_token=operator_token,
            executor_recovery=recovery_adapter,
            executor_recovery_timeout_seconds=timeout_seconds,
        )

    class Handler(BaseHTTPRequestHandler):
        server_version = "QEWorkspace/2.0"

        def send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_bytes(self, status, body, *, media_type, filename):
            self.send_response(status)
            self.send_header("Content-Type", media_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def error(self, status, code, message):
            self.send_json(status, {"error": {"code": code, "message": message}})

        def require_same_origin_json(self):
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise ProjectError("Content-Type must be application/json")
            origin = self.headers.get("Origin")
            if origin:
                parsed_origin = urlparse(origin)
                request_host = self.headers.get("Host", "").lower()
                if parsed_origin.scheme not in {"http", "https"} or parsed_origin.netloc.lower() != request_host:
                    raise ProjectError("Cross-origin request is not allowed")

        def read_body(self, *, max_bytes=65536):
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ProjectError("Invalid Content-Length") from exc
            if size > max_bytes:
                raise RequestTooLargeError(f"Request body exceeds the {max_bytes}-byte limit")
            if not 1 <= size <= max_bytes:
                raise ProjectError(f"Request body must be between 1 and {max_bytes} bytes")
            try:
                value = json.loads(self.rfile.read(size))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProjectError("Request body must be valid JSON") from exc
            if not isinstance(value, dict):
                raise ProjectError("Request body must be a JSON object")
            return value

        def handle_quality_assets(self, method):
            parsed = urlparse(self.path)
            parts = [unquote(item) for item in parsed.path.strip("/").split("/")]
            if len(parts) < 4 or parts[:2] != ["api", "projects"] or parts[2] == "" or parts[3] != "quality-assets":
                return False
            project_id = parts[2]
            if not ID_PATTERN.fullmatch(project_id):
                self.error(404, "not_found", "Project was not found")
                return True
            tail = parts[4:]
            try:
                if method == "POST" and tail == ["discover"]:
                    self.send_json(201, {"snapshot": assets.discover(project_id)})
                elif method == "GET" and tail == ["summary"]:
                    self.send_json(200, assets.summary(project_id))
                elif method == "GET" and tail == ["snapshots"]:
                    self.send_json(200, assets.snapshots(project_id))
                elif method == "GET" and tail == ["relationships"]:
                    self.send_json(200, assets.relationships(project_id))
                elif method == "GET" and len(tail) == 1 and tail[0] in {"apis", "schemas"}:
                    query = parse_qs(parsed.query).get("q", [""])[0]
                    self.send_json(200, assets.list_assets(project_id, tail[0], query))
                elif method == "GET" and len(tail) == 2 and tail[0] in {"apis", "schemas"}:
                    self.send_json(200, assets.get_asset(project_id, tail[0], tail[1]))
                elif method == "GET" and len(tail) == 2 and tail[0] == "assets":
                    self.send_json(200, assets.get_asset_reference(project_id, tail[1]))
                elif method == "POST" and tail == ["diffs"]:
                    data = self.read_body()
                    base = str(data.get("base_snapshot_id", "")).strip()
                    head = str(data.get("head_snapshot_id", "")).strip()
                    if not base or not head:
                        raise QualityAssetError("base_snapshot_id and head_snapshot_id are required")
                    self.send_json(201, assets.compare(project_id, base, head))
                elif method == "GET" and len(tail) == 2 and tail[0] == "diffs":
                    self.send_json(200, assets.get_diff(project_id, tail[1]))
                else:
                    self.error(404, "not_found", "Resource was not found")
                return True
            except QualityAssetNotFoundError as exc:
                self.error(404, "asset_not_found", str(exc))
            except (QualityAssetError, ProjectNotFoundError) as exc:
                self.error(400, "invalid_request", str(exc))
            except Exception:
                self.error(500, "internal_error", "The quality asset request could not be completed")
            return True


        def handle_ai_analysis(self, method):
            parsed = urlparse(self.path)
            parts = [unquote(item) for item in parsed.path.strip("/").split("/")]
            if len(parts) < 5 or parts[:2] != ["api", "projects"] or parts[3] != "quality-assets":
                return False
            project_id = parts[2]
            tail = parts[4:]
            is_analysis_route = bool(tail and tail[0] == "analyses")
            is_diff_analysis_route = method == "POST" and len(tail) == 3 and tail[0] == "diffs" and tail[2] == "analyses"
            if not (is_analysis_route or is_diff_analysis_route):
                return False
            if not ID_PATTERN.fullmatch(project_id):
                self.error(404, "not_found", "Project was not found")
                return True
            try:
                if method == "POST" and len(tail) == 3 and tail[0] == "diffs" and tail[2] == "analyses":
                    self.send_json(201, {"analysis": analyses.create(project_id, tail[1])})
                elif method == "GET" and tail == ["analyses"]:
                    self.send_json(200, analyses.list(project_id))
                elif method == "GET" and len(tail) == 2 and tail[0] == "analyses":
                    self.send_json(200, {"analysis": analyses.get(project_id, tail[1])})
                elif method == "POST" and len(tail) == 4 and tail[0] == "analyses" and tail[2] == "proposals" and tail[3].endswith("-review"):
                    self.error(404, "not_found", "Resource was not found")
                elif method == "POST" and len(tail) == 5 and tail[0] == "analyses" and tail[2] == "proposals" and tail[4] == "review":
                    data = self.read_body()
                    self.send_json(200, {"analysis": analyses.review(
                        project_id, tail[1], tail[3], str(data.get("decision", "")),
                        str(data.get("note", "")), "local-user"
                    )})
                else:
                    self.error(404, "not_found", "Resource was not found")
                return True
            except (AnalysisNotFoundError, ProjectNotFoundError) as exc:
                self.error(404, "analysis_not_found", str(exc))
            except AnalysisError as exc:
                self.error(400, "invalid_analysis_request", str(exc))
            except Exception:
                self.error(500, "internal_error", "The AI analysis request could not be completed")
            return True

        def handle_test_assets(self, method):
            parsed = urlparse(self.path)
            parts = [unquote(item) for item in parsed.path.strip("/").split("/")]
            if len(parts) < 5 or parts[:2] != ["api", "projects"] or parts[3] != "quality-assets" or parts[4] != "test-assets":
                return False
            project_id = parts[2]
            if not ID_PATTERN.fullmatch(project_id):
                self.error(404, "not_found", "Project was not found")
                return True
            tail = parts[5:]
            try:
                if method == "GET" and tail == ["regression-plans"]:
                    self.send_json(200, regression_plans.list(project_id))
                elif method == "GET" and len(tail) == 2 and tail[0] == "regression-plans":
                    self.send_json(200, {"plan": regression_plans.get(project_id, tail[1])})
                elif method == "GET" and len(tail) == 3 and tail[0] == "regression-plans" and tail[2] == "execution-tasks":
                    plan_id = tail[1]
                    regression_plans.get(project_id, plan_id)
                    tasks = execution_tasks.list_tasks(project_id, plan_id)
                    self.send_json(200, {"tasks": [__import__("dataclasses").asdict(task) for task in tasks],
                                         "execution": {"available": False, "reason": "Docker 执行器尚未在 Web 服务中配置"}})
                elif method == "GET" and len(tail) == 4 and tail[0] == "regression-plans" and tail[2] == "execution-tasks":
                    plan_id, task_id = tail[1], tail[3]
                    regression_plans.get(project_id, plan_id)
                    task = execution_tasks.load_task(project_id, plan_id, task_id)
                    self.send_json(200, {"task": __import__("dataclasses").asdict(task)})
                elif method == "POST" and len(tail) == 5 and tail[0] == "regression-plans" and tail[2] == "execution-tasks" and tail[4] == "resolve":
                    plan_id, task_id = tail[1], tail[3]
                    regression_plans.get(project_id, plan_id)
                    data = self.read_body()
                    expected_fields = {
                        "operator", "reason", "operator_resolution_id", "expected_task_version",
                    }
                    if set(data) != expected_fields:
                        raise ProjectError("Operator resolution body contains missing or unsupported fields")
                    service = build_operator_resolution_service(project_id)
                    resolved = service.revalidate_quarantined_task(
                        project_id, plan_id, task_id,
                        operator=data["operator"],
                        reason=data["reason"],
                        operator_resolution_id=data["operator_resolution_id"],
                        expected_task_version=data["expected_task_version"],
                        token=self.headers.get("X-QE-Operator-Token", ""),
                    )
                    audit_event = next((
                        event for event in execution_tasks.list_operator_resolution_events(
                            project_id, plan_id
                        )
                        if event.get("event_id") == data["operator_resolution_id"]
                    ), None)
                    if audit_event is None:
                        raise ExecutionTaskConflict(
                            "Operator resolution committed without a readable audit event"
                        )
                    self.send_json(200, {
                        "task": __import__("dataclasses").asdict(resolved),
                        "audit_event": audit_event,
                    })
                elif method == "POST" and len(tail) == 4 and tail[0] == "regression-plans" and tail[2] == "execution-tasks" and tail[3] == "start":
                    self.error(503, "execution_unavailable", "Docker 执行环境尚未配置，当前不能启动真实执行")
                elif method == "POST" and tail == ["regression-plans"]:
                    data = self.read_body()
                    selected = data.get("selected_case_ids", [])
                    self.send_json(201, {"plan": regression_plans.create(
                        project_id, str(data.get("diff_id", "")), selected,
                        data.get("note", ""), "local-user"
                    )})
                elif method == "POST" and tail == ["regression-selection"]:
                    data = self.read_body()
                    selected = data.get("selected_case_ids", [])
                    if not isinstance(selected, list):
                        raise RegressionSelectionError("selected_case_ids must be an array")
                    self.send_json(200, regression.build(project_id, str(data.get("diff_id", "")), selected))
                elif method == "GET" and not tail:
                    self.send_json(200, test_assets.list(project_id))
                elif method == "GET" and len(tail) == 2 and tail[0] in {"scenarios", "cases"}:
                    self.send_json(200, {"asset": test_assets.get(project_id, tail[0], tail[1])})
                elif method == "POST" and len(tail) == 5 and tail[0] == "analyses" and tail[2] == "proposals" and tail[4] == "convert":
                    self.send_json(201, test_assets.convert_proposal(project_id, tail[1], tail[3]))
                elif method == "PATCH" and len(tail) == 3 and tail[0] in {"scenarios", "cases"} and tail[2] == "status":
                    data = self.read_body()
                    self.send_json(200, {"asset": test_assets.update_status(
                        project_id, tail[0], tail[1], str(data.get("status", "")),
                        str(data.get("expected_updated_at", ""))
                    )})
                else:
                    self.error(404, "not_found", "Resource was not found")
                return True
            except (TestAssetNotFoundError, AnalysisNotFoundError, RegressionPlanNotFoundError,
                    ExecutionTaskNotFound, ProjectNotFoundError) as exc:
                self.error(404, "test_asset_not_found", str(exc))
            except PermissionError as exc:
                self.error(403, "operator_forbidden", str(exc))
            except ExecutionTaskConflict as exc:
                self.error(409, "execution_task_conflict", str(exc))
            except RuntimeError as exc:
                self.error(503, "execution_unavailable", str(exc))
            except TestAssetConflictError as exc:
                self.error(409, "test_asset_conflict", str(exc))
            except (ProjectError, TestAssetServiceError, RegressionSelectionError, RegressionPlanError, ExecutionTaskError) as exc:
                self.error(400, "invalid_test_asset_request", str(exc))
            except Exception:
                self.error(500, "internal_error", "The test asset request could not be completed")
            return True

        def do_GET(self):
            parsed_path = urlparse(self.path)
            path = parsed_path.path
            requirement_match = re.fullmatch(r"/api/projects/([^/]+)/requirements", path)
            if requirement_match:
                project_id = requirement_match.group(1)
                try:
                    registry.get(project_id)
                    self.send_json(200, {"requirements": requirements.list_for_project(project_id)})
                except ProjectNotFoundError:
                    self.error(404, "project_not_found", "Project was not found")
                except Exception:
                    self.error(500, "internal_error", "Requirements could not be loaded")
                return
            run_match = re.fullmatch(r"/api/projects/([^/]+)/verification-runs(?:/([a-f0-9]{32}))?(?:/artifacts/([a-f0-9]{32}))?", path)
            if run_match:
                project_id, run_id, artifact_id = run_match.groups()
                try:
                    registry.get(project_id)
                    if artifact_id:
                        run = verification_records.load_run(run_id)
                        if run.project_id != project_id:
                            self.error(404, "verification_run_not_found", "Verification run was not found")
                            return
                        artifact = verification_records.load_artifact(artifact_id)
                        if artifact.run_id != run_id:
                            self.error(404, "verification_artifact_not_found", "Verification artifact was not found")
                            return
                        verification_artifact_root.mkdir(parents=True, exist_ok=True)
                        reader = VerificationRunService(dispatch=None, reconciliation=None,
                                                        repository=verification_records,
                                                        artifact_root=verification_artifact_root)
                        data = reader.read_artifact(artifact_id)
                        self.send_bytes(200, data, media_type=artifact.media_type,
                                        filename=Path(artifact.relative_path).name)
                    elif run_id:
                        run = verification_records.load_run(run_id)
                        if run.project_id != project_id:
                            self.error(404, "verification_run_not_found", "Verification run was not found")
                            return
                        bundle = {
                            "run": record_to_dict(run),
                            "executions": [record_to_dict(item) for item in verification_records.list_executions(run_id)],
                            "case_results": [record_to_dict(item) for item in verification_records.list_case_results(run_id)],
                            "reports": [record_to_dict(item) for item in verification_records.list_reports(run_id)],
                            "artifacts": [record_to_dict(item) for item in verification_records.list_artifacts(run_id)],
                        }
                        self.send_json(200, {"verification": bundle})
                    else:
                        query = parse_qs(parsed_path.query)
                        try:
                            limit = int(query.get("limit", ["100"])[0])
                        except ValueError:
                            raise ProjectError("limit must be an integer")
                        if not 1 <= limit <= 500:
                            raise ProjectError("limit must be between 1 and 500")
                        runs = sorted(verification_records.list_runs(project_id),
                                      key=lambda item: (item.created_at, item.run_id), reverse=True)[:limit]
                        items = []
                        for run in runs:
                            results = verification_records.list_case_results(run.run_id)
                            outcomes = {}
                            for result in results:
                                outcomes[result.outcome] = outcomes.get(result.outcome, 0) + 1
                            reports = verification_records.list_reports(run.run_id)
                            items.append({
                                "run": record_to_dict(run),
                                "case_result_counts": outcomes,
                                "case_result_total": len(results),
                                "report_count": len(reports),
                                "artifact_count": len(verification_records.list_artifacts(run.run_id)),
                            })
                        self.send_json(200, {"verifications": items})
                except ProjectNotFoundError:
                    self.error(404, "project_not_found", "Project was not found")
                except VerificationRecordNotFoundError:
                    self.error(404, "verification_record_not_found", "Verification record was not found")
                except ValueError as exc:
                    self.error(400, "verification_record_invalid", str(exc))
                except OSError:
                    self.error(503, "verification_artifact_unavailable", "Verification artifact storage is unavailable")
                return
            verification_match = re.fullmatch(r"/api/projects/([^/]+)/verification-tasks(?:/([a-f0-9]{32}))?", path)
            if verification_match:
                project_id, verification_id = verification_match.groups()
                try:
                    registry.get(project_id)
                    if verification_id:
                        record = verification_tasks.load(verification_id)
                        if record.project_id != project_id:
                            self.error(404, "verification_task_not_found", "Verification task was not found")
                            return
                        self.send_json(200, {"task": verification_task_payload(record)})
                    else:
                        project = registry.get(project_id)
                        sync_warnings = sync_project_task_records(registry, project_id, project.get("repository_url"), verification_tasks)
                        query = parse_qs(parsed_path.query)
                        records = verification_tasks.list_for_project(project_id, limit=100)
                        commit_filter = query.get("commit_sha", [""])[0].lower()
                        verdict_filter = query.get("verdict", [""])[0].upper()
                        decision_filter = query.get("decision", [""])[0].lower()
                        records = [item for item in records
                                   if (not commit_filter or item.target_commit_sha.startswith(commit_filter))
                                   and (not verdict_filter or item.verdict == verdict_filter)
                                   and (not decision_filter or item.human_decision == decision_filter)]
                        self.send_json(200, {"tasks": [verification_task_payload(item) for item in records],
                                             "sync_warnings": sync_warnings})
                except ProjectNotFoundError:
                    self.error(404, "project_not_found", "Project was not found")
                except VerificationRecordNotFoundError:
                    self.error(404, "verification_task_not_found", "Verification task was not found")
                except VerificationRecordConflictError as exc:
                    self.error(409, "verification_task_conflict", str(exc))
                except ValueError as exc:
                    self.error(500, "verification_task_corrupt", str(exc))
                return
            task_match = re.fullmatch(r"/api/verification-tasks/([a-f0-9]{32})", path)
            if task_match:
                task_id = task_match.group(1)
                try:
                    inbox = collaboration_inbox_path(registry)
                    task = read_task_snapshot(inbox, task_id)
                    events = read_task_events(inbox, task_id)
                    report = read_task_report(inbox, task_id)
                    validate_task_report_matches_snapshot(report, task)
                    if task is None and not events and report is None:
                        self.error(404, "task_not_found", "Claude test task was not found")
                        return
                    record = None
                    if task is not None:
                        project_id = resolve_project_for_repository(registry, task["repository_url"])
                        record = verification_tasks.sync_task(task, events, report, project_id=project_id)
                    else:
                        try:
                            record = verification_tasks.load(task_id)
                        except VerificationRecordNotFoundError:
                            pass
                    latest = events[-1] if events else None
                    self.send_json(200, {"task_id": task_id, "status": latest.get("status") if latest else "queued",
                                         "latest_event": latest, "report": report,
                                         "task": ({key: task[key] for key in ("project_id", "repository_url",
                                                   "base_commit_sha", "target_commit_sha", "requirement_snapshot",
                                                   "code_change", "task_sha256", "created_at")} if task else None),
                                         "verification_id": record.verification_id if record else None,
                                         "project_id": record.project_id if record else None})
                except TaskInboxConfigurationError as exc:
                    if record_created:
                        verification_tasks.delete(task_id)
                    self.error(503, "task_inbox_misconfigured", str(exc))
                except PermissionError:
                    self.error(503, "task_inbox_unavailable", "The shared collaboration task inbox is not readable")
                except TaskRecordCorruptError as exc:
                    self.error(500, "task_record_corrupt", str(exc))
                except OSError:
                    self.error(503, "task_inbox_unavailable", "The shared collaboration task inbox is unavailable")
                return
            try:
                if self.handle_test_assets("GET"):
                    return
                if self.handle_ai_analysis("GET"):
                    return
                if self.handle_quality_assets("GET"):
                    return
                if path == "/api/technology-stacks":
                    self.send_json(200, {"languages": [
                        {"value": key, "label": LANGUAGE_LABELS[key], "frameworks": [
                            {"value": item.casefold().replace(" ", "-"), "label": item}
                            for item in frameworks
                        ]} for key, frameworks in LANGUAGE_FRAMEWORKS.items()
                    ]})
                    return
                if path == "/api/health":
                    self.send_json(200, {"status": "ok"})
                    return
                if path == "/api/projects":
                    items = registry.list()
                    for item in items:
                        item["connection"] = registry.connection(item["id"])
                    self.send_json(200, {"projects": items})
                    return
                if path == "/api/git/branches":
                    repository_url = parse_qs(urlparse(self.path).query).get("url", [""])[0]
                    self.send_json(200, registry.remote_branches(repository_url))
                    return
                if path == "/api/git/inspect":
                    query = parse_qs(parsed_path.query)
                    repository_url = query.get("url", [""])[0]
                    branch = query.get("branch", [""])[0] or None
                    self.send_json(200, registry.inspect_remote(repository_url, branch))
                    return
                branch_match = re.fullmatch(r"/api/projects/([^/]+)/branches", path)
                if branch_match:
                    self.send_json(200, registry.branches(branch_match.group(1)))
                    return
                match = re.fullmatch(r"/api/projects/([^/]+)(?:/(connection|revisions))?", path)
                if match:
                    project_id, action = match.groups()
                    if not ID_PATTERN.fullmatch(project_id):
                        self.error(404, "not_found", "Project was not found")
                    elif action == "connection":
                        self.send_json(200, registry.connection(project_id))
                    elif action == "revisions":
                        query = parse_qs(parsed_path.query)
                        try:
                            page = int(query.get("page", ["1"])[0])
                            limit = int(query.get("limit", ["50"])[0])
                        except ValueError:
                            raise ProjectError("page and limit must be integers")
                        refresh = query.get("refresh", ["0"])[0] == "1"
                        self.send_json(200, {"page": page, "limit": limit,
                                             "revisions": registry.revisions(project_id, limit=limit, page=page, refresh=refresh)})
                    else:
                        item = registry.get(project_id)
                        item["connection"] = registry.connection(project_id)
                        self.send_json(200, {"project": item})
                    return
                if path in ("/", "/index.html"):
                    self.send_static()
                    return
                self.error(404, "not_found", "Resource was not found")
            except ProjectNotFoundError as exc:
                self.error(404, "not_found", str(exc))
            except ProjectError as exc:
                self.error(400, "invalid_request", str(exc))
            except Exception:
                self.error(500, "internal_error", "The server could not complete the request")

        def do_POST(self):
            if self.handle_test_assets("POST"):
                return
            if self.handle_ai_analysis("POST"):
                return
            if self.handle_quality_assets("POST"):
                return
            path = urlparse(self.path).path
            decision_match = re.fullmatch(r"/api/projects/([^/]+)/verification-tasks/([a-f0-9]{32})/decisions", path)
            if decision_match:
                project_id, verification_id = decision_match.groups()
                try:
                    self.require_same_origin_json()
                    data = self.read_body()
                    registry.get(project_id)
                    record = verification_tasks.load(verification_id)
                    if record.project_id != project_id:
                        self.error(404, "verification_task_not_found", "Verification task was not found")
                        return
                    decision = str(data.get("decision", "")).strip().lower()
                    note = data.get("note", "")
                    if decision not in {"accepted", "rejected", "accepted_with_follow_up"} or not isinstance(note, str):
                        raise ProjectError("decision or note is invalid")
                    updated = verification_tasks.append_decision(
                        verification_id, decision=decision, actor="local-user", note=note
                    )
                    self.send_json(201, {"task": verification_task_payload(updated)})
                except ProjectNotFoundError:
                    self.error(404, "project_not_found", "Project was not found")
                except VerificationRecordNotFoundError:
                    self.error(404, "verification_task_not_found", "Verification task was not found")
                except VerificationRecordConflictError as exc:
                    self.error(409, "verification_task_conflict", str(exc))
                except (ProjectError, ValueError) as exc:
                    self.error(400, "invalid_verification_task_decision", str(exc))
                return
            requirement_create_match = re.fullmatch(r"/api/projects/([^/]+)/requirements", path)
            if requirement_create_match:
                project_id = requirement_create_match.group(1)
                try:
                    self.require_same_origin_json()
                    data = self.read_body()
                    registry.get(project_id)
                    item = requirements.create(project_id, title=data.get("title"),
                        description=data.get("description", ""), acceptance_criteria=data.get("acceptance_criteria"))
                    self.send_json(201, {"requirement": item})
                except ProjectNotFoundError:
                    self.error(404, "project_not_found", "Project was not found")
                except (RequirementError, TypeError) as exc:
                    self.error(400, "invalid_requirement", str(exc))
                return
            requirement_confirm_match = re.fullmatch(r"/api/projects/([^/]+)/requirements/([a-f0-9-]{36})/versions/([0-9]+)/confirm", path)
            if requirement_confirm_match:
                project_id, requirement_id, version = requirement_confirm_match.groups()
                try:
                    self.require_same_origin_json()
                    registry.get(project_id)
                    item = requirements.confirm(project_id, requirement_id, int(version))
                    self.send_json(200, {"requirement": item})
                except ProjectNotFoundError:
                    self.error(404, "project_not_found", "Project was not found")
                except RequirementNotFoundError as exc:
                    self.error(404, "requirement_not_found", str(exc))
                except RequirementError as exc:
                    self.error(400, "invalid_requirement", str(exc))
                return
            task_create_match = re.fullmatch(r"/api/projects/([^/]+)/verification-tasks", path)
            if task_create_match:
                project_id = task_create_match.group(1)
                record_created = False
                task_target = None
                try:
                    self.require_same_origin_json()
                    data = self.read_body(max_bytes=10000)
                    project = registry.get(project_id)
                    requirement_id = str(data.get("requirement_id", "")).strip()
                    version = data.get("requirement_version")
                    if type(version) is not int or version < 1:
                        raise ProjectError("requirement_version must be a positive integer")
                    snapshot = requirements.load_confirmed_snapshot(project_id, requirement_id, version)
                    change = build_code_change(project, str(data.get("base_commit_sha", "")).strip().lower(),
                                               str(data.get("target_commit_sha", "")).strip().lower())
                    task_id = uuid4().hex
                    created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                    task = {"schema_version": 2, "task_id": task_id, "project_id": project_id,
                            "created_at": created_at, "repository_url": change["repository_url"],
                            "base_commit_sha": change["base_commit_sha"],
                            "target_commit_sha": change["target_commit_sha"],
                            "requirement_snapshot": snapshot, "code_change": change["code_change"],
                            "status": "queued"}
                    task["task_sha256"] = sha256(json.dumps(task, ensure_ascii=False, sort_keys=True,
                        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
                    inbox = collaboration_inbox_path(registry)
                    inbox.mkdir(parents=True, exist_ok=True)
                    inbox = inbox.resolve(strict=True)
                    task_target = inbox / (task_id + ".json")
                    verification_tasks.sync_task(task, [], None, project_id=project_id)
                    record_created = True
                    temporary = inbox / (task_id + ".json.tmp")
                    try:
                        with temporary.open("x", encoding="utf-8") as stream:
                            json.dump(task, stream, ensure_ascii=False, sort_keys=True, indent=2)
                            stream.write(chr(10))
                            stream.flush()
                            os.fsync(stream.fileno())
                        os.replace(temporary, task_target)
                        directory_fd = os.open(inbox, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                        try:
                            os.fsync(directory_fd)
                        finally:
                            os.close(directory_fd)
                    finally:
                        try:
                            temporary.unlink()
                        except FileNotFoundError:
                            pass
                    self.send_json(201, {"task": {key: task[key] for key in ("task_id", "project_id",
                        "created_at", "repository_url", "base_commit_sha", "target_commit_sha", "task_sha256")}})
                except RequestTooLargeError as exc:
                    self.error(413, "request_too_large", str(exc))
                except TaskInboxConfigurationError as exc:
                    self.error(503, "task_inbox_misconfigured", str(exc))
                except RequirementNotFoundError as exc:
                    self.error(409, "requirement_not_confirmed", str(exc))
                except (ProjectError, RequirementError, CodeChangeError) as exc:
                    self.error(400, "invalid_verification_task", str(exc))
                except FileExistsError:
                    if record_created:
                        verification_tasks.delete(task_id)
                    self.error(409, "task_id_conflict", "A task with this ID already exists")
                except OSError:
                    if record_created:
                        verification_tasks.delete(task_id)
                    if task_target is not None:
                        try:
                            task_target.unlink()
                        except FileNotFoundError:
                            pass
                    self.error(503, "task_inbox_unavailable", "The shared execution inbox is unavailable")
                except Exception:
                    if record_created:
                        verification_tasks.delete(task_id)
                    if task_target is not None:
                        try:
                            task_target.unlink()
                        except FileNotFoundError:
                            pass
                    self.error(500, "internal_error", "The verification task could not be created")
                return
            if path not in {"/api/projects", "/api/projects/clone"}:
                self.error(404, "not_found", "Resource was not found")
                return
            try:
                data = self.read_body()
                if path == "/api/projects/clone":
                    item = registry.clone_project(
                        repository_url=str(data.get("repository_url", "")),
                        branch=str(data.get("branch", "")),
                        name=str(data.get("name", "")).strip() or None,
                        language=str(data.get("language", "")).strip() or None,
                        framework=str(data.get("framework", "")).strip() or None,
                        notes=str(data.get("notes", "")),
                    )
                else:
                    item = registry.register(
                        name=str(data.get("name", "")), path=str(data.get("path", "")),
                        language=str(data["language"]).strip() if data.get("language") else None,
                        framework=str(data["framework"]).strip() if data.get("framework") else None,
                        notes=str(data.get("notes", "")),
                        test_branch=str(data.get("test_branch", "")).strip() or None,
                    )
                item["connection"] = registry.connection(item["id"])
                self.send_json(201, {"project": item})
            except ProjectError as exc:
                self.error(400, "invalid_project", str(exc))
            except Exception:
                self.error(500, "internal_error", "The server could not complete the request")

        def do_PATCH(self):
            if self.handle_test_assets("PATCH"):
                return
            self.error(404, "not_found", "Resource was not found")

        def do_PUT(self):
            match = re.fullmatch(r"/api/projects/([0-9a-f-]{36})", urlparse(self.path).path)
            if not match:
                self.error(404, "not_found", "Resource was not found")
                return
            try:
                data = self.read_body()
                item = registry.update(
                    match.group(1),
                    name=data.get("name"),
                    language=data.get("language"),
                    framework=data.get("framework"),
                    notes=data.get("notes"),
                    test_branch=data.get("test_branch"),
                )
                item["connection"] = registry.connection(item["id"])
                self.send_json(200, {"project": item})
            except ProjectNotFoundError as exc:
                self.error(404, "not_found", str(exc))
            except ProjectError as exc:
                self.error(400, "invalid_project", str(exc))
            except Exception:
                self.error(500, "internal_error", "The server could not complete the request")

        def do_DELETE(self):
            match = re.fullmatch(r"/api/projects/([0-9a-f-]{36})", urlparse(self.path).path)
            if not match:
                self.error(404, "not_found", "Resource was not found")
                return
            try:
                item = registry.delete(match.group(1))
                self.send_json(200, {"deleted_project": item, "working_copy_preserved": True})
            except ProjectNotFoundError as exc:
                self.error(404, "not_found", str(exc))
            except Exception:
                self.error(500, "internal_error", "The project could not be unregistered")

        def send_static(self):
            target = (STATIC / "index.html").resolve()
            if target.parent != STATIC.resolve() or not target.is_file():
                self.error(404, "not_found", "Resource was not found")
                return
            body = target.read_bytes()
            content_type = mimetypes.guess_type(target.name)[0] or "text/html"
            self.send_response(200)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main():
    roots = tuple(Path(p).expanduser() for p in os.environ.get("QE_ALLOWED_PROJECT_ROOTS", "").split(os.pathsep) if p.strip())
    if not roots:
        raise SystemExit("Set QE_ALLOWED_PROJECT_ROOTS to trusted absolute project directories.")

    storage_root = Path(os.environ.get("QE_PLATFORM_DATA_ROOT", ".workspace/platform")).expanduser()
    storage_root.mkdir(parents=True, exist_ok=True)
    database = storage_root / "projects.sqlite3"  # retained as a filesystem-root compatibility attribute only
    engine = None
    try:
        engine = create_database_engine()
        check_database(engine)
        if not inspect(engine).has_table("projects"):
            raise RuntimeError("projects table is missing")
    except Exception as exc:
        if engine is not None:
            engine.dispose()
        raise SystemExit(
            "QEP PostgreSQL is unavailable or not migrated; verify QE_DATABASE_URL and apply Alembic migrations."
        ) from exc

    registry = ProjectRegistry(database, roots, engine=engine)
    try:
        builtin_path = os.environ.get("QE_BUILTIN_PROJECT_PATH")
        if not builtin_path:
            candidate = roots[0] / "ruoyi"
            if candidate.is_dir():
                builtin_path = str(candidate)
            else:
                known = next((item for item in registry.list()
                              if item["name"].casefold() in {"ruoyi-vue", "ruoyi"}
                              or Path(item["path"]).name.casefold() == "ruoyi"), None)
                if known:
                    builtin_path = known["path"]
        if builtin_path:
            resolved_builtin = Path(builtin_path).expanduser().resolve()
            if resolved_builtin.exists():
                try:
                    registry.ensure_builtin(
                        name=os.environ.get("QE_BUILTIN_PROJECT_NAME", resolved_builtin.name),
                        path=str(resolved_builtin),
                        language=os.environ.get("QE_BUILTIN_PROJECT_LANGUAGE", "Java"),
                        framework=os.environ.get("QE_BUILTIN_PROJECT_FRAMEWORK", "Spring Boot"),
                        notes=os.environ.get("QE_BUILTIN_PROJECT_NOTES", "平台内置项目"),
                    )
                except ProjectError as exc:
                    raise SystemExit("Unable to initialize built-in project: " + str(exc)) from exc
        asset_root = os.environ.get("QE_QUALITY_ASSET_ROOT", str(storage_root / "quality-assets"))
        quality_assets = QualityAssetService(registry, asset_root)
        host = os.environ.get("QE_HOST", "127.0.0.1")
        port = int(os.environ.get("QE_PORT", "8765"))
        server = ThreadingHTTPServer((host, port), create_handler(registry, quality_assets))
        print("Quality Engineering Workspace: http://{}:{}".format(host, port))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
