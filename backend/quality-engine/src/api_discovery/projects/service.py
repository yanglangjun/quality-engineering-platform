"""Safe local Git project registry; Git access is read-only."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import subprocess
from uuid import uuid4

class ProjectError(ValueError):
    pass

class ProjectNotFoundError(ProjectError):
    pass

class ProjectRegistry:
    def __init__(self, database, allowed_roots, git_timeout=5.0):
        if not allowed_roots:
            raise ProjectError("At least one allowed project root must be configured")
        self.database = Path(database).expanduser().resolve()
        self.roots = tuple(Path(p).expanduser().resolve() for p in allowed_roots)
        self.git_timeout = git_timeout
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._db()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS projects (
                project_id TEXT PRIMARY KEY, name TEXT NOT NULL,
                source_path TEXT NOT NULL UNIQUE, language TEXT, framework TEXT,
                notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")

    def _db(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _git(self, path, *args):
        try:
            result = subprocess.run(
                ["git", "-C", str(path), *args], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=self.git_timeout, shell=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ProjectError("Git query failed or timed out") from exc
        if result.returncode:
            raise ProjectError("Git query failed: " + (result.stderr.strip()[:240] or "unknown error"))
        return result.stdout

    def _path(self, value):
        if not str(value).strip() or not Path(value).expanduser().is_absolute():
            raise ProjectError("Project path must be an absolute path")
        try:
            path = Path(value).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ProjectError("Project path does not exist or cannot be resolved") from exc
        if not path.is_dir():
            raise ProjectError("Project path must be a directory")
        if not any(path == root or root in path.parents for root in self.roots):
            raise ProjectError("Project path is outside the configured allowed roots")
        try:
            top = self._git(path, "rev-parse", "--show-toplevel").strip()
        except ProjectError as exc:
            if "not a git repository" in str(exc).lower():
                raise ProjectError("The selected directory is not a Git repository") from exc
            raise
        if not top:
            raise ProjectError("The selected directory is not a Git repository")
        if Path(top).resolve() != path:
            raise ProjectError("Register the Git repository root, not a subdirectory")
        return path

    @staticmethod
    def _row(row):
        return {"id": row["project_id"], "name": row["name"], "path": row["source_path"],
                "language": row["language"], "framework": row["framework"],
                "notes": row["notes"], "created_at": row["created_at"]}

    def register(self, *, name, path, language=None, framework=None, notes=""):
        name = name.strip()
        if not name or len(name) > 120:
            raise ProjectError("Project name must contain 1 to 120 characters")
        if len(notes) > 2000:
            raise ProjectError("Notes must not exceed 2000 characters")
        if any(v is not None and len(v) > 80 for v in (language, framework)):
            raise ProjectError("Language and framework must not exceed 80 characters")
        resolved = self._path(path)
        project_id = str(uuid4())
        try:
            with closing(self._db()) as db, db:
                db.execute("INSERT INTO projects VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (project_id, name, str(resolved), language or None, framework or None,
                     notes, datetime.now(timezone.utc).isoformat()))
        except sqlite3.IntegrityError as exc:
            raise ProjectError("This Git repository is already registered") from exc
        return self.get(project_id)

    def list(self):
        with closing(self._db()) as db:
            rows = db.execute("SELECT * FROM projects ORDER BY created_at DESC, name COLLATE NOCASE").fetchall()
        return [self._row(row) for row in rows]

    def get(self, project_id):
        with closing(self._db()) as db:
            row = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
        if row is None:
            raise ProjectNotFoundError("Project was not found")
        return self._row(row)

    def connection(self, project_id):
        project = self.get(project_id)
        try:
            path = self._path(project["path"])
            head = self._git(path, "rev-parse", "HEAD").strip()
            branch = self._git(path, "branch", "--show-current").strip() or None
            status = self._git(path, "status", "--porcelain=v1", "--untracked-files=normal")
            return {"available": True, "path": str(path), "branch": branch, "head": head,
                    "dirty": bool(status.strip()), "changed_files": len(status.splitlines())}
        except ProjectError as exc:
            return {"available": False, "path": project["path"], "error": str(exc)}

    def revisions(self, project_id, limit=50):
        if not 1 <= limit <= 100:
            raise ProjectError("Revision limit must be between 1 and 100")
        path = self._path(self.get(project_id)["path"])
        output = self._git(path, "log", "-{}".format(limit), "--date=iso-strict",
                           "--format=%H%x1f%s%x1f%an%x1f%aI%x1f%P")
        result = []
        for line in output.splitlines():
            fields = line.split("\x1f")
            if len(fields) != 5:
                continue
            sha, message, author, authored_at, parents = fields
            result.append({"sha": sha, "short_sha": sha[:12], "message": message,
                           "author": author, "authored_at": authored_at,
                           "parents": parents.split() if parents else []})
        return result
