"""QEP HTTP application for requirements, verification tasks, and human decisions."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler
import json
import mimetypes
import os
from pathlib import Path
import re
from datetime import datetime, timezone
from hashlib import sha256
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from qep.projects import ProjectError, ProjectNotFoundError, ProjectRegistry
from qep.requirements import RequirementError, RequirementNotFoundError, RequirementService
from qep.verification import (
    CodeChangeError, VerificationTaskError, VerificationTaskNotFoundError,
    VerificationTaskService, build_code_change,
)
from sqlalchemy import inspect, text


MAX_JSON_BYTES = 3_000_000
TASK_ID_RE = re.compile(r"^[a-f0-9]{32}$")
SHA_RE = re.compile(r"^[a-f0-9]{40}$")
DIGEST_RE = re.compile(r"^[a-f0-9]{64}$")
TASK_STATUS_DIRS = ("", "processing", "ready", "running", "completed", "failed", "blocked", "cancelled")
EVENT_STATUSES = {"claimed", "prepared", "running", "completed", "failed", "blocked", "cancelled"}
VERDICTS = {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE", "NEEDS_HUMAN_REVIEW"}
STATIC = Path(__file__).resolve().parents[5] / "frontend" / "dist"
FALLBACK_STATIC = Path(__file__).resolve().parent / "static"


class TaskInboxConfigurationError(RuntimeError):
    pass


class TaskRecordCorruptError(ValueError):
    pass


def _canonical(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def collaboration_inbox_path(registry) -> Path:
    value = os.environ.get("QE_COLLABORATION_TASK_INBOX", "").strip()
    if not value:
        raise TaskInboxConfigurationError("QE_COLLABORATION_TASK_INBOX must be configured")
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise TaskInboxConfigurationError("QE_COLLABORATION_TASK_INBOX must be an absolute path")
    return path


def validate_task_repository_url(value: str) -> str:
    parsed = urlparse(value)
    parts = parsed.path.strip("/").split("/")
    if (parsed.scheme != "https" or parsed.netloc.lower() != "github.com"
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or len(parts) != 2 or any(not re.fullmatch(r"[A-Za-z0-9_.-]+", p) or p.startswith(".") for p in parts)):
        raise ProjectError("Repository must be a credential-free GitHub HTTPS repository URL")
    return value


def _task_path(inbox: Path, task_id: str) -> Path | None:
    if not TASK_ID_RE.fullmatch(task_id):
        raise TaskRecordCorruptError("task_id is invalid")
    matches = []
    for folder in TASK_STATUS_DIRS:
        candidate = inbox / folder / (task_id + ".json") if folder else inbox / (task_id + ".json")
        if candidate.is_file() and not candidate.is_symlink():
            matches.append(candidate)
    if not matches:
        return None
    if len(matches) > 1:
        try:
            snapshots = [candidate.read_bytes() for candidate in matches]
        except OSError as exc:
            raise TaskRecordCorruptError("task snapshots could not be compared") from exc
        if any(value != snapshots[0] for value in snapshots[1:]):
            raise TaskRecordCorruptError("duplicate lifecycle snapshots contain different immutable task content")
        matches.sort(key=lambda candidate: candidate.stat().st_mtime_ns, reverse=True)
    return matches[0]


def read_task_snapshot(inbox: Path, task_id: str) -> dict | None:
    path = _task_path(inbox, task_id)
    if path is None:
        return None
    try:
        task = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TaskRecordCorruptError("task snapshot could not be decoded") from exc
    required = {"schema_version", "task_id", "project_id", "created_at", "repository_url",
                "base_commit_sha", "target_commit_sha", "requirement_snapshot", "code_change",
                "status", "task_sha256"}
    if (not isinstance(task, dict) or set(task) != required or task.get("schema_version") != 2
            or task.get("task_id") != task_id or task.get("status") != "queued"
            or not isinstance(task.get("project_id"), str) or not task["project_id"].strip()
            or not SHA_RE.fullmatch(str(task.get("base_commit_sha", "")))
            or not SHA_RE.fullmatch(str(task.get("target_commit_sha", "")))
            or task["base_commit_sha"] == task["target_commit_sha"]
            or not isinstance(task.get("requirement_snapshot"), dict)
            or not isinstance(task.get("code_change"), dict)):
        raise TaskRecordCorruptError("task snapshot does not match the QEP verification contract")
    try:
        datetime.fromisoformat(task["created_at"].replace("Z", "+00:00"))
        validate_task_repository_url(task["repository_url"])
        requirement = task["requirement_snapshot"]
        req_fields = {"requirement_id", "version", "title", "description", "acceptance_criteria", "content_sha256"}
        if set(requirement) != req_fields:
            raise ValueError("requirement snapshot fields are invalid")
        req_content = {key: requirement[key] for key in req_fields - {"content_sha256"}}
        if sha256(_canonical(req_content)).hexdigest() != requirement["content_sha256"]:
            raise ValueError("requirement snapshot digest mismatch")
        change = task["code_change"]
        if set(change) != {"diff_format", "diff", "diff_sha256", "changed_files"}:
            raise ValueError("code change fields are invalid")
        if change.get("diff_format") != "git-unified-diff" or not isinstance(change.get("diff"), str) or not change["diff"].strip():
            raise ValueError("Diff content is invalid")
        if sha256(change["diff"].encode("utf-8")).hexdigest() != change["diff_sha256"]:
            raise ValueError("Diff digest mismatch")
        unsigned = dict(task)
        digest = unsigned.pop("task_sha256")
        if not DIGEST_RE.fullmatch(str(digest)) or sha256(_canonical(unsigned)).hexdigest() != digest:
            raise ValueError("task digest mismatch")
    except (ValueError, TypeError, KeyError) as exc:
        raise TaskRecordCorruptError("task snapshot contains invalid immutable content") from exc
    return task


def read_task_events(inbox: Path, task_id: str) -> list[dict]:
    path = inbox / "events" / (task_id + ".jsonl")
    if not path.exists():
        return []
    if path.is_symlink() or not path.is_file():
        raise TaskRecordCorruptError("task event stream must be a regular file")
    result = []
    seen = set()
    sequences = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise TaskRecordCorruptError(f"event line {line_number} is invalid JSON") from exc
        required = {"schema_version", "event_id", "task_id", "run_id", "sequence", "status", "occurred_at", "details"}
        if (not isinstance(event, dict) or set(event) != required or event.get("schema_version") != 2
                or event.get("task_id") != task_id or not TASK_ID_RE.fullmatch(str(event.get("event_id", "")))
                or not TASK_ID_RE.fullmatch(str(event.get("run_id", "")))
                or event.get("status") not in EVENT_STATUSES or type(event.get("sequence")) is not int
                or not isinstance(event.get("details"), dict)):
            raise TaskRecordCorruptError(f"event line {line_number} violates the event contract")
        key = (event["run_id"], event["sequence"])
        if event["event_id"] in seen or key in sequences:
            raise TaskRecordCorruptError("event identity or sequence is duplicated")
        expected = sequences.get(event["run_id"], 0) + 1
        if event["sequence"] != expected:
            raise TaskRecordCorruptError("event sequence is not contiguous within its run")
        datetime.fromisoformat(event["occurred_at"].replace("Z", "+00:00"))
        seen.add(event["event_id"])
        sequences[key[0]] = event["sequence"]
        result.append(event)
    return result


def read_task_reports(inbox: Path, task: dict) -> list[dict]:
    directory = inbox / "reports" / task["task_id"]
    if not directory.exists():
        return []
    if directory.is_symlink() or not directory.is_dir():
        raise TaskRecordCorruptError("task report directory is invalid")
    reports = []
    for path in sorted(directory.glob("*.json")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TaskRecordCorruptError("verification report could not be decoded") from exc
        expected = {
            "task_id": task["task_id"], "project_id": task["project_id"],
            "repository_url": task["repository_url"], "base_commit_sha": task["base_commit_sha"],
            "target_commit_sha": task["target_commit_sha"], "task_sha256": task["task_sha256"],
            "requirement_snapshot_sha256": task["requirement_snapshot"]["content_sha256"],
            "diff_sha256": task["code_change"]["diff_sha256"],
        }
        if not isinstance(report, dict) or any(report.get(key) != value for key, value in expected.items()):
            raise TaskRecordCorruptError("verification report does not match the immutable task")
        if report.get("run_id") != path.stem or report.get("verdict") not in VERDICTS:
            raise TaskRecordCorruptError("verification report run identity or verdict is invalid")
        if not isinstance(report.get("findings"), list) or not isinstance(report.get("evidence"), list):
            raise TaskRecordCorruptError("verification report findings and evidence must be arrays")
        reports.append(report)
    return reports


def read_task_report(inbox: Path, task_id: str) -> dict | None:
    task = read_task_snapshot(inbox, task_id)
    if task is None:
        return None
    reports = read_task_reports(inbox, task)
    return reports[-1] if reports else None


def _write_task_file(inbox: Path, task: dict) -> None:
    inbox.mkdir(parents=True, exist_ok=True)
    target = inbox / (task["task_id"] + ".json")
    payload = json.dumps(task, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if target.exists():
        existing = json.loads(target.read_text(encoding="utf-8"))
        if existing != task:
            raise TaskRecordCorruptError("an existing Inbox task has different immutable content")
        return
    temporary = inbox / (task["task_id"] + ".json.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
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


def create_handler(registry: ProjectRegistry):
    if getattr(registry, "engine", None) is None:
        raise RuntimeError("QEP requires a configured PostgreSQL engine")
    requirements = RequirementService(registry.engine)
    tasks = VerificationTaskService(registry.engine)

    class Handler(BaseHTTPRequestHandler):
        server_version = "QEP"

        def _headers(self, content_type: str, length: int):
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; img-src 'self' data:")
        
        def send_json(self, status: int, value: dict):
            body = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
            self.send_response(status)
            self._headers("application/json; charset=utf-8", len(body))
            self.end_headers()
            self.wfile.write(body)

        def error(self, status: int, code: str, message: str):
            self.send_json(status, {"error": {"code": code, "message": message}})

        def read_body(self, max_bytes: int = MAX_JSON_BYTES) -> dict:
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise ValueError("Content-Type must be application/json")
            length = self.headers.get("Content-Length")
            if not length or not length.isdigit():
                raise ValueError("Content-Length is required")
            size = int(length)
            if size > max_bytes:
                raise OverflowError("request body exceeds the configured size limit")
            raw = self.rfile.read(size)
            try:
                value = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("request body must be valid UTF-8 JSON") from exc
            if not isinstance(value, dict):
                raise ValueError("request body must be a JSON object")
            return value

        def require_same_origin_json(self):
            origin = self.headers.get("Origin")
            host = self.headers.get("Host")
            if origin and urlparse(origin).netloc.lower() != (host or "").lower():
                raise PermissionError("cross-origin state changes are not allowed")

        def _dispatch_pending(self):
            try:
                inbox = collaboration_inbox_path(registry)
            except TaskInboxConfigurationError:
                return
            for item in tasks.pending_dispatches(limit=100):
                try:
                    _write_task_file(inbox, item["payload"])
                    tasks.mark_dispatched(item["task_id"])
                except Exception as exc:
                    tasks.mark_dispatch_failed(item["task_id"], str(exc))

        def _sync_task(self, task_id: str):
            try:
                inbox = collaboration_inbox_path(registry)
                task = read_task_snapshot(inbox, task_id)
                if task is None:
                    return tasks.get_by_id(task_id)
                events = read_task_events(inbox, task_id)
                reports = read_task_reports(inbox, task)
                if not events and not reports:
                    return tasks.get_by_id(task_id)
                if not reports:
                    return tasks.sync_execution(task_id, events)
                result = None
                for report in reports:
                    result = tasks.sync_execution(task_id, events, report)
                return result or tasks.get_by_id(task_id)
            except TaskInboxConfigurationError:
                return tasks.get_by_id(task_id)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            self._dispatch_pending()
            if path == "/api/health":
                try:
                    with registry.engine.connect() as connection:
                        connection.execute(text("SELECT 1"))
                    self.send_json(200, {"status": "ok", "database": "postgresql"})
                except Exception:
                    self.error(503, "database_unavailable", "PostgreSQL is unavailable")
                return
            if path == "/api/projects":
                self.send_json(200, {"projects": registry.list()})
                return
            project_revisions = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/revisions", path)
            if project_revisions:
                project_id = project_revisions.group(1)
                try:
                    limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
                    self.send_json(200, {"revisions": registry.revisions(project_id, limit=limit)})
                except ProjectNotFoundError as exc:
                    self.error(404, "project_not_found", str(exc))
                except ProjectError as exc:
                    self.error(400, "invalid_project", str(exc))
                except Exception:
                    self.error(500, "internal_error", "Project revisions could not be loaded")
                return
            project_match = re.fullmatch(r"/api/projects/([a-f0-9-]{36})", path)
            if project_match:
                try:
                    project = registry.get(project_match.group(1))
                    project["connection"] = registry.connection(project_match.group(1))
                    self.send_json(200, {"project": project})
                except ProjectNotFoundError as exc:
                    self.error(404, "project_not_found", str(exc))
                except Exception:
                    self.error(500, "internal_error", "Project could not be loaded")
                return
            requirement_match = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/requirements", path)
            if requirement_match:
                project_id = requirement_match.group(1)
                try:
                    registry.get(project_id)
                    self.send_json(200, {"requirements": requirements.list_for_project(project_id)})
                except ProjectNotFoundError as exc:
                    self.error(404, "project_not_found", str(exc))
                except Exception:
                    self.error(500, "internal_error", "Requirements could not be loaded")
                return
            project_tasks_match = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/verification-tasks", path)
            if project_tasks_match:
                project_id = project_tasks_match.group(1)
                try:
                    registry.get(project_id)
                    records = tasks.list_for_project(project_id)
                    synced = [self._sync_task(item["task_id"]) for item in records]
                    self.send_json(200, {"tasks": synced})
                except ProjectNotFoundError as exc:
                    self.error(404, "project_not_found", str(exc))
                except Exception:
                    self.error(500, "internal_error", "Verification tasks could not be loaded")
                return
            project_task_match = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/verification-tasks/([a-f0-9]{32})", path)
            if project_task_match:
                project_id, task_id = project_task_match.groups()
                try:
                    self.send_json(200, {"task": self._sync_task(task_id) if tasks.get(project_id, task_id) else None})
                except VerificationTaskNotFoundError as exc:
                    self.error(404, "task_not_found", str(exc))
                except Exception:
                    self.error(500, "internal_error", "Verification task could not be loaded")
                return
            task_match = re.fullmatch(r"/api/verification-tasks/([a-f0-9]{32})", path)
            if task_match:
                try:
                    self.send_json(200, {"task": self._sync_task(task_match.group(1))})
                except VerificationTaskNotFoundError as exc:
                    self.error(404, "task_not_found", str(exc))
                except Exception:
                    self.error(500, "internal_error", "Verification task could not be loaded")
                return
            if path == "/" or not path.startswith("/api/"):
                self.send_static(path)
                return
            self.error(404, "not_found", "Resource was not found")

        def do_POST(self):
            path = urlparse(self.path).path
            self._dispatch_pending()
            try:
                self.require_same_origin_json()
                data = self.read_body()
                if path == "/api/projects":
                    item = registry.register(
                        name=str(data.get("name", "")), path=str(data.get("path", "")),
                        language=str(data["language"]).strip() if data.get("language") else None,
                        framework=str(data["framework"]).strip() if data.get("framework") else None,
                        notes=str(data.get("notes", "")),
                    )
                    self.send_json(201, {"project": item})
                    return
                requirement_create = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/requirements", path)
                if requirement_create:
                    project_id = requirement_create.group(1)
                    registry.get(project_id)
                    item = requirements.create(
                        project_id, title=data.get("title"), description=data.get("description", ""),
                        acceptance_criteria=data.get("acceptance_criteria"),
                    )
                    self.send_json(201, {"requirement": item})
                    return
                requirement_confirm = re.fullmatch(
                    r"/api/projects/([a-f0-9-]{36})/requirements/([a-f0-9-]{36})/versions/([0-9]+)/confirm", path
                )
                if requirement_confirm:
                    project_id, requirement_id, version = requirement_confirm.groups()
                    registry.get(project_id)
                    item = requirements.confirm(project_id, requirement_id, int(version))
                    self.send_json(200, {"requirement": item})
                    return
                task_create = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/verification-tasks", path)
                if task_create:
                    project_id = task_create.group(1)
                    project = registry.get(project_id)
                    requirement_id = str(data.get("requirement_id", "")).strip()
                    version = data.get("requirement_version")
                    if type(version) is not int or version < 1:
                        raise VerificationTaskError("requirement_version must be a positive integer")
                    snapshot = requirements.load_confirmed_snapshot(project_id, requirement_id, version)
                    change = build_code_change(project, str(data.get("base_commit_sha", "")).strip().lower(),
                                               str(data.get("target_commit_sha", "")).strip().lower())
                    task = {
                        "schema_version": 2, "task_id": uuid4().hex, "project_id": project_id,
                        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                        "repository_url": change["repository_url"],
                        "base_commit_sha": change["base_commit_sha"], "target_commit_sha": change["target_commit_sha"],
                        "requirement_snapshot": snapshot, "code_change": change["code_change"], "status": "queued",
                    }
                    task["task_sha256"] = sha256(_canonical(task)).hexdigest()
                    tasks.create(task)
                    self._dispatch_pending()
                    record = tasks.get(project_id, task["task_id"])
                    self.send_json(201, {"task": record})
                    return
                retry = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/verification-tasks/([a-f0-9]{32})/retry", path)
                if retry:
                    project_id, task_id = retry.groups()
                    tasks.retry(project_id, task_id)
                    self._dispatch_pending()
                    self.send_json(202, {"task": tasks.get(project_id, task_id)})
                    return
                decision = re.fullmatch(r"/api/projects/([a-f0-9-]{36})/verification-tasks/([a-f0-9]{32})/decisions", path)
                if decision:
                    project_id, task_id = decision.groups()
                    actor = str(data.get("actor") or "local-user")
                    updated = tasks.append_decision(project_id, task_id,
                        decision=data.get("decision"), actor=actor, note=data.get("note", ""))
                    self.send_json(201, {"task": updated})
                    return
                self.error(404, "not_found", "Resource was not found")
            except OverflowError as exc:
                self.error(413, "request_too_large", str(exc))
            except PermissionError as exc:
                self.error(403, "forbidden", str(exc))
            except ProjectNotFoundError as exc:
                self.error(404, "project_not_found", str(exc))
            except RequirementNotFoundError as exc:
                self.error(409, "requirement_not_confirmed", str(exc))
            except (ProjectError, RequirementError, VerificationTaskError, CodeChangeError, ValueError) as exc:
                self.error(400, "invalid_request", str(exc))
            except Exception:
                self.error(500, "internal_error", "The server could not complete the request")

        def send_static(self, requested_path: str):
            preferred = STATIC if STATIC.is_dir() else FALLBACK_STATIC
            root = preferred.resolve()
            relative = requested_path.lstrip("/") or "index.html"
            candidate = (root / relative).resolve()
            if root not in candidate.parents and candidate != root:
                self.error(404, "not_found", "Resource was not found")
                return
            if candidate.is_dir():
                candidate = candidate / "index.html"
            if not candidate.is_file():
                candidate = root / "index.html"
            if not candidate.is_file():
                self.error(404, "not_found", "Frontend build is unavailable")
                return
            body = candidate.read_bytes()
            content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
            self.send_response(200)
            self._headers(content_type, len(body))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main():
    roots = tuple(Path(item).expanduser() for item in os.environ.get("QE_ALLOWED_PROJECT_ROOTS", "").split(os.pathsep) if item.strip())
    if not roots:
        raise SystemExit("Set QE_ALLOWED_PROJECT_ROOTS to trusted absolute project directories.")
    storage_root = Path(os.environ.get("QE_PLATFORM_DATA_ROOT", ".workspace/platform")).expanduser()
    storage_root.mkdir(parents=True, exist_ok=True)
    engine = None
    try:
        from qep.persistence import check_database, create_database_engine
        engine = create_database_engine()
        check_database(engine)
        if not inspect(engine).has_table("verification_tasks"):
            raise RuntimeError("QEP schema is not migrated to the verification domain")
        registry = ProjectRegistry(storage_root / "registry", roots, engine=engine)
        host = os.environ.get("QE_HOST", "127.0.0.1")
        port = int(os.environ.get("QE_PORT", "8765"))
        from http.server import ThreadingHTTPServer
        server = ThreadingHTTPServer((host, port), create_handler(registry))
        print("Quality Engineering Platform: http://{}:{}".format(host, port))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    except Exception as exc:
        if engine is not None:
            engine.dispose()
        raise SystemExit("QEP PostgreSQL or application initialization failed: " + str(exc)) from exc
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
