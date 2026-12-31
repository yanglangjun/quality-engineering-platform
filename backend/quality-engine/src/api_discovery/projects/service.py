"""Project registry with safe local and remote Git project onboarding."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import subprocess
from uuid import uuid4


class ProjectError(ValueError):
    pass


class ProjectNotFoundError(ProjectError):
    pass


LANGUAGE_FRAMEWORKS = {
    "java": ["Spring Boot", "Quarkus", "Micronaut", "Other"],
    "python": ["Django", "Flask", "FastAPI", "Other"],
    "javascript": ["Express", "NestJS", "Next.js", "Other"],
    "typescript": ["NestJS", "Next.js", "Express", "Other"],
    "go": ["Gin", "Echo", "Fiber", "Other"],
    "csharp": ["ASP.NET Core", "Other"],
    "other": ["Other"],
}
LANGUAGE_LABELS = {
    "java": "Java", "python": "Python", "javascript": "JavaScript",
    "typescript": "TypeScript", "go": "Go", "csharp": "C#", "other": "Other",
}
LANGUAGE_ALIASES = {"jave": "java", "jvm": "java", "js": "javascript", "ts": "typescript",
                    "golang": "go", "c#": "csharp", ".net": "csharp"}
FRAMEWORK_ALIASES = {
    "springboot": "Spring Boot", "spring-boot": "Spring Boot", "spring": "Spring Boot",
    "spring mvc": "Spring Boot", "spring-mvc": "Spring Boot",
    "nestjs": "NestJS", "nextjs": "Next.js", "asp.net": "ASP.NET Core",
}


class ProjectRegistry:
    def __init__(self, database, allowed_roots, git_timeout=30.0):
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
            columns = {row["name"] for row in db.execute("PRAGMA table_info(projects)")}
            migrations = {
                "source_type": "TEXT NOT NULL DEFAULT 'local'",
                "repository_url": "TEXT",
                "default_branch": "TEXT",
                "test_branch": "TEXT",
            }
            for name, declaration in migrations.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE projects ADD COLUMN {name} {declaration}")
            # Repair the known legacy typo and normalize common historical labels.
            db.execute("UPDATE projects SET language='Java' WHERE lower(language)='jave'")
            db.execute("UPDATE projects SET language='Java' WHERE lower(language)='jvm'")
            db.execute("UPDATE projects SET framework='Spring Boot' WHERE lower(replace(framework, ' ', '')) IN ('springboot','spring-mvc','springmvc','spring')")
        with closing(self._db()) as db:
            legacy = db.execute("SELECT project_id, source_path FROM projects WHERE test_branch IS NULL OR test_branch=''").fetchall()
        for row in legacy:
            try:
                branch = self._run(["git", "-C", row["source_path"], "branch", "--show-current"]).strip()
            except ProjectError:
                continue
            if branch:
                with closing(self._db()) as db, db:
                    db.execute("UPDATE projects SET test_branch=? WHERE project_id=?", (branch, row["project_id"]))

    def _db(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _run(self, args, *, cwd=None, timeout=None):
        try:
            result = subprocess.run(
                args, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout or self.git_timeout,
                shell=False, env={**__import__("os").environ, "GIT_TERMINAL_PROMPT": "0"},
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ProjectError("Git operation failed or timed out") from exc
        if result.returncode:
            message = result.stderr.strip() or result.stdout.strip() or "unknown error"
            raise ProjectError("Git operation failed: " + message[:300])
        return result.stdout

    def _git(self, path, *args):
        return self._run(["git", "-C", str(path), *args])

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
    def _technology(language, framework):
        raw_language = (language or "").strip()
        key = LANGUAGE_ALIASES.get(raw_language.casefold(), raw_language.casefold())
        if not key:
            return None, None
        if key not in LANGUAGE_FRAMEWORKS:
            raise ProjectError("Unsupported language. Choose a language from the technology list.")
        label = LANGUAGE_LABELS[key]
        raw_framework = (framework or "").strip()
        if not raw_framework:
            return label, None
        framework_key = FRAMEWORK_ALIASES.get(raw_framework.casefold(), raw_framework)
        choices = LANGUAGE_FRAMEWORKS[key]
        match = next((item for item in choices if item.casefold() == framework_key.casefold()), None)
        if match is None:
            raise ProjectError("The selected framework is not supported for " + label)
        return label, match

    @staticmethod
    def _row(row):
        return {
            "id": row["project_id"], "name": row["name"], "path": row["source_path"],
            "language": row["language"], "framework": row["framework"],
            "notes": row["notes"], "created_at": row["created_at"],
            "source_type": row["source_type"] if "source_type" in row.keys() else "local",
            "repository_url": row["repository_url"] if "repository_url" in row.keys() else None,
            "default_branch": row["default_branch"] if "default_branch" in row.keys() else None,
            "test_branch": row["test_branch"] if "test_branch" in row.keys() else None,
        }

    def _insert(self, *, name, path, language=None, framework=None, notes="", source_type="local",
                repository_url=None, default_branch=None, test_branch=None):
        name = str(name).strip()
        if not name or len(name) > 120:
            raise ProjectError("Project name must contain 1 to 120 characters")
        if len(notes) > 2000:
            raise ProjectError("Notes must not exceed 2000 characters")
        language, framework = self._technology(language, framework)
        resolved = self._path(path)
        current_branch = self._git(resolved, "branch", "--show-current").strip() or None
        selected_branch = test_branch or current_branch
        if selected_branch and current_branch != selected_branch:
            raise ProjectError("The selected test branch must be checked out before project registration")
        project_id = str(uuid4())
        try:
            with closing(self._db()) as db, db:
                db.execute("""INSERT INTO projects
                    (project_id,name,source_path,language,framework,notes,created_at,
                     source_type,repository_url,default_branch,test_branch)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (project_id, name, str(resolved), language, framework, notes,
                     datetime.now(timezone.utc).isoformat(), source_type, repository_url,
                     default_branch, selected_branch))
        except sqlite3.IntegrityError as exc:
            raise ProjectError("This Git repository is already registered") from exc
        return self.get(project_id)

    def register(self, *, name, path, language=None, framework=None, notes="", test_branch=None,
                 source_type="local"):
        return self._insert(name=name, path=path, language=language, framework=framework,
                            notes=notes, test_branch=test_branch, source_type=source_type)

    def ensure_builtin(self, *, name, path, language="Java", framework="Spring Boot", notes="平台内置项目"):
        resolved = Path(path).expanduser().resolve()
        existing = next((item for item in self.list()
                         if Path(item["path"]).expanduser().resolve() == resolved), None)
        if existing:
            with closing(self._db()) as db, db:
                db.execute("UPDATE projects SET source_type='builtin' WHERE project_id=?", (existing["id"],))
            return self.get(existing["id"])
        return self.register(name=name, path=str(resolved), language=language, framework=framework,
                             notes=notes, source_type="builtin")

    @staticmethod
    def _validate_remote(url):
        value = str(url or "").strip()
        if len(value) > 2048:
            raise ProjectError("Git repository URL is too long")
        if not (value.startswith("https://") or value.startswith("ssh://") or
                re.match(r"^[^/@:\s]+@[^/:\s]+:.+", value)):
            raise ProjectError("Only HTTPS or SSH Git repository URLs are supported")
        if value.startswith("https://") and re.match(r"^https://[^/]*@", value):
            raise ProjectError("Do not embed credentials in the Git URL; configure Git credentials locally instead")
        if any(ord(char) < 32 for char in value):
            raise ProjectError("Invalid Git repository URL")
        return value

    def remote_branches(self, repository_url):
        url = self._validate_remote(repository_url)
        output = self._run(["git", "ls-remote", "--symref", url, "HEAD", "refs/heads/*"], timeout=self.git_timeout)
        branches = []
        default_branch = None
        for line in output.splitlines():
            if line.startswith("ref: ") and line.endswith(" HEAD"):
                default_branch = line[5:-5].removeprefix("refs/heads/")
            else:
                _sha, separator, ref = line.partition("\t")
                if separator and ref.startswith("refs/heads/"):
                    branch = ref.removeprefix("refs/heads/")
                    if branch and branch not in branches:
                        branches.append(branch)
        if not branches:
            raise ProjectError("No accessible branches were found in the Git repository")
        if default_branch not in branches:
            default_branch = branches[0]
        return {"branches": branches, "default_branch": default_branch}

    def inspect_remote(self, repository_url, branch=None):
        """Inspect a remote repository using the service user's configured Git credentials."""
        url = self._validate_remote(repository_url)
        remote = self.remote_branches(url)
        selected = str(branch or remote["default_branch"]).strip()
        if selected not in remote["branches"]:
            raise ProjectError("The selected branch does not exist in the remote repository")
        with tempfile.TemporaryDirectory(prefix="qep-git-inspect-") as temporary:
            target = Path(temporary) / "repository"
            self._run([
                "git", "clone", "--depth", "1", "--no-tags", "--single-branch",
                "--branch", selected, "--", url, str(target),
            ], timeout=max(self.git_timeout, 300.0))
            language, framework = self._detect_technology(target)
        return {
            "repository_url": url,
            "branches": remote["branches"],
            "default_branch": remote["default_branch"],
            "selected_branch": selected,
            "language": language,
            "framework": framework,
        }

    @staticmethod
    def _detect_technology(path):
        root = Path(path)
        if list(root.glob("pom.xml")) or list(root.glob("build.gradle*")):
            language = "Java"
            text = ""
            for manifest in list(root.glob("pom.xml")) + list(root.glob("build.gradle*")):
                try:
                    text += manifest.read_text(encoding="utf-8", errors="ignore")[:200000]
                except OSError:
                    pass
            framework = "Spring Boot" if "spring-boot" in text or "springframework" in text else None
            return language, framework
        if (root / "go.mod").is_file():
            return "Go", None
        if list(root.glob("*.csproj")) or list(root.glob("*.sln")):
            return "C#", "ASP.NET Core" if list(root.rglob("Program.cs")) else None
        if (root / "pyproject.toml").is_file() or (root / "requirements.txt").is_file():
            text = ""
            for manifest in (root / "pyproject.toml", root / "requirements.txt"):
                if manifest.is_file():
                    text += manifest.read_text(encoding="utf-8", errors="ignore")[:100000]
            framework = next((name for token, name in (("fastapi", "FastAPI"), ("django", "Django"), ("flask", "Flask")) if token in text.lower()), None)
            return "Python", framework
        package = root / "package.json"
        if package.is_file():
            try:
                data = __import__("json").loads(package.read_text(encoding="utf-8"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            except (OSError, ValueError):
                deps = {}
            language = "TypeScript" if (root / "tsconfig.json").exists() else "JavaScript"
            framework = next((name for key, name in (("next", "Next.js"), ("@nestjs/core", "NestJS"), ("express", "Express")) if key in deps), None)
            return language, framework
        return None, None

    def clone_project(self, *, repository_url, branch, name=None, language=None, framework=None, notes=""):
        url = self._validate_remote(repository_url)
        existing = next((item for item in self.list()
                         if (item.get("repository_url") or "").rstrip("/").removesuffix(".git").casefold()
                         == url.rstrip("/").removesuffix(".git").casefold()), None)
        if existing:
            raise ProjectError("This remote Git repository is already registered; edit its existing project instead")
        branch = str(branch or "").strip()
        if not branch or len(branch) > 250 or branch.startswith("-"):
            raise ProjectError("A valid test branch must be selected before cloning")
        remote = self.remote_branches(url)
        if branch not in remote["branches"]:
            raise ProjectError("The selected branch does not exist in the remote repository")
        root = self.roots[0] / "clones"
        root.mkdir(parents=True, exist_ok=True)
        root = root.resolve()
        if not any(root == allowed or allowed in root.parents for allowed in self.roots):
            raise ProjectError("The managed clone directory resolves outside the configured allowed roots")
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (name or url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git"))).strip(".-")[:80]
        slug = slug or "project"
        target = root / (slug + "-" + uuid4().hex[:8])
        try:
            self._run(["git", "clone", "--no-tags", "--branch", branch,
                       "--", url, str(target)], timeout=max(self.git_timeout, 300.0))
            detected_language, detected_framework = self._detect_technology(target)
            language = language or detected_language
            framework = framework or detected_framework
            project_name = name or url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
            return self._insert(name=project_name, path=str(target), language=language,
                                framework=framework, notes=notes, source_type="clone",
                                repository_url=url, default_branch=remote["default_branch"],
                                test_branch=branch)
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            raise

    def update(self, project_id, *, name=None, language=None, framework=None, notes=None, test_branch=None):
        current = self.get(project_id)
        updates = {}
        if name is not None:
            value = str(name).strip()
            if not value or len(value) > 120:
                raise ProjectError("Project name must contain 1 to 120 characters")
            updates["name"] = value
        if language is not None or framework is not None:
            selected_language = language if language is not None else current["language"]
            selected_framework = framework if framework is not None else current["framework"]
            normalized = self._technology(selected_language, selected_framework)
            updates["language"], updates["framework"] = normalized
        if notes is not None:
            if len(str(notes)) > 2000:
                raise ProjectError("Notes must not exceed 2000 characters")
            updates["notes"] = str(notes)
        if test_branch is not None and test_branch != current.get("test_branch"):
            if not str(test_branch).strip() or str(test_branch).startswith("-") or len(str(test_branch)) > 250:
                raise ProjectError("Invalid test branch name")
            path = self._path(current["path"])
            status = self._git(path, "status", "--porcelain=v1", "--untracked-files=normal")
            if status.strip():
                raise ProjectError("Commit or discard worktree changes before switching the test branch")
            branches = self._git(path, "branch", "--format=%(refname:short)").splitlines()
            if test_branch not in branches:
                remote_refs = self._git(path, "branch", "-r", "--format=%(refname:short)").splitlines()
                remote_ref = next((item for item in remote_refs if item.endswith("/" + test_branch)), None)
                if remote_ref:
                    self._git(path, "switch", "--track", "-c", test_branch, remote_ref)
                else:
                    raise ProjectError("The selected test branch is not available in the local clone")
            else:
                self._git(path, "switch", test_branch)
            updates["test_branch"] = test_branch
        if updates:
            assignments = ", ".join(f"{key}=?" for key in updates)
            with closing(self._db()) as db, db:
                db.execute(f"UPDATE projects SET {assignments} WHERE project_id=?",
                           (*updates.values(), project_id))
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

    def delete(self, project_id):
        """Unregister a project without deleting its managed working copy."""
        project = self.get(project_id)
        with closing(self._db()) as db, db:
            db.execute("DELETE FROM projects WHERE project_id=?", (project_id,))
        return project

    def branches(self, project_id):
        project = self.get(project_id)
        path = self._path(project["path"])
        local = self._git(path, "branch", "--format=%(refname:short)").splitlines()
        remote = self._git(path, "branch", "-r", "--format=%(refname:short)").splitlines()
        values = sorted(set(local + [item.split("/", 1)[1] for item in remote if "/" in item]),
                        key=str.casefold)
        current = self._git(path, "branch", "--show-current").strip() or None
        return {"branches": values, "test_branch": project.get("test_branch") or current}

    def connection(self, project_id):
        project = self.get(project_id)
        try:
            path = self._path(project["path"])
            head = self._git(path, "rev-parse", "HEAD").strip()
            branch = self._git(path, "branch", "--show-current").strip() or None
            status = self._git(path, "status", "--porcelain=v1", "--untracked-files=normal")
            return {"available": True, "path": str(path), "branch": branch, "head": head,
                    "dirty": bool(status.strip()), "changed_files": len(status.splitlines()),
                    "test_branch": project.get("test_branch") or branch}
        except ProjectError as exc:
            return {"available": False, "path": project["path"], "error": str(exc),
                    "test_branch": project.get("test_branch")}

    def revisions(self, project_id, limit=50, page=1, refresh=False):
        if not 1 <= limit <= 100:
            raise ProjectError("Revision limit must be between 1 and 100")
        if page < 1:
            raise ProjectError("Revision page must be greater than or equal to 1")
        project = self.get(project_id)
        path = self._path(project["path"])
        revision_ref = "HEAD"
        if refresh and project.get("repository_url"):
            branch = project.get("test_branch") or project.get("default_branch")
            if not branch or self._git(path, "check-ref-format", "--branch", branch).strip() != branch:
                raise ProjectError("The configured test branch is not a valid Git branch")
            remote_ref = "refs/remotes/origin/" + branch
            self._git(path, "fetch", "--no-tags", "origin", "+" + "refs/heads/" + branch + ":" + remote_ref)
            revision_ref = remote_ref
        output = self._git(path, "log", "-{}".format(limit), "--skip={}".format((page - 1) * limit),
                           "--date=iso-strict", "--date-order",
                           "--format=%H%x1f%s%x1f%an%x1f%aI%x1f%at%x1f%P", revision_ref)
        result = []
        for line in output.splitlines():
            fields = line.split("\x1f")
            if len(fields) != 6:
                continue
            sha, message, author, authored_at, authored_timestamp, parents = fields
            result.append({"sha": sha, "short_sha": sha[:12], "message": message,
                           "author": author, "authored_at": authored_at,
                           "authored_timestamp": int(authored_timestamp),
                           "parents": parents.split() if parents else []})
        result.sort(key=lambda item: item["authored_timestamp"], reverse=True)
        for item in result:
            item.pop("authored_timestamp", None)
        return result
