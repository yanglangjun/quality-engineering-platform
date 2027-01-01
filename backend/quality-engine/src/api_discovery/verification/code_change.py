"""Resolve an immutable Git Diff from a registered project checkout."""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit


class CodeChangeError(ValueError):
    pass


def _git(path: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(path), *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60, shell=False,
            env={"PATH": __import__("os").environ.get("PATH", "/usr/bin:/bin"),
                 "HOME": __import__("os").environ.get("HOME", ""),
                 "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1",
                 "GIT_CONFIG_GLOBAL": __import__("os").devnull, "LC_ALL": "C.UTF-8"},
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CodeChangeError("Unable to inspect the registered Git repository") from exc
    if result.returncode:
        raise CodeChangeError("Git could not resolve the requested code change: " + (result.stderr.strip() or "unknown error")[:300])
    return result.stdout


def _repository_url(project: dict, path: Path) -> str:
    value = project.get("repository_url") or _git(path, "remote", "get-url", "origin").strip()
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or parsed.netloc.lower() != "github.com" or parsed.username
            or parsed.password or parsed.query or parsed.fragment
            or not re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:[.]git)?/?", parsed.path)):
        raise CodeChangeError("The registered project must have a credential-free GitHub HTTPS origin")
    return value


def build_code_change(project: dict, base_commit_sha: str, target_commit_sha: str) -> dict:
    for name, value in (("base_commit_sha", base_commit_sha), ("target_commit_sha", target_commit_sha)):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
            raise CodeChangeError(f"{name} must be a full lowercase 40-character Commit SHA")
    if base_commit_sha == target_commit_sha:
        raise CodeChangeError("base_commit_sha and target_commit_sha must differ")
    path = Path(project["path"]).expanduser().resolve(strict=True)
    for revision in (base_commit_sha, target_commit_sha):
        _git(path, "cat-file", "-e", revision + "^{commit}")
    try:
        _git(path, "merge-base", "--is-ancestor", base_commit_sha, target_commit_sha)
    except CodeChangeError as exc:
        raise CodeChangeError("base_commit_sha must be an ancestor of target_commit_sha") from exc
    diff = _git(path, "diff", "--no-ext-diff", "--no-renames", "--unified=3",
                base_commit_sha, target_commit_sha).strip()
    if not diff:
        raise CodeChangeError("The selected commits contain no code changes")
    if len(diff.encode("utf-8")) > 2_000_000:
        raise CodeChangeError("The selected Diff exceeds the 2 MB verification-task limit")
    name_status = _git(path, "diff", "--name-status", "--no-renames", base_commit_sha, target_commit_sha)
    numstat = _git(path, "diff", "--numstat", "--no-renames", base_commit_sha, target_commit_sha)
    counts = {}
    for line in numstat.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            additions = int(parts[0]) if parts[0].isdigit() else 0
            deletions = int(parts[1]) if parts[1].isdigit() else 0
            counts[parts[2]] = (additions, deletions)
    changed_files = []
    status_map = {"A": "added", "M": "modified", "D": "removed", "C": "copied", "R": "renamed"}
    for line in name_status.splitlines():
        parts = line.split("\t")
        if len(parts) != 2 or parts[0] not in status_map:
            continue
        file_path = parts[1]
        additions, deletions = counts.get(file_path, (0, 0))
        changed_files.append({"path": file_path, "status": status_map[parts[0]],
                              "additions": additions, "deletions": deletions})
    return {
        "repository_url": _repository_url(project, path),
        "base_commit_sha": base_commit_sha,
        "target_commit_sha": target_commit_sha,
        "code_change": {
            "diff_format": "git-unified-diff",
            "diff": diff,
            "diff_sha256": hashlib.sha256(diff.encode("utf-8")).hexdigest(),
            "changed_files": changed_files,
        },
    }
