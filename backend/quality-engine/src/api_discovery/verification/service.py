"""End-to-end platform-owned verification orchestration (P5.3.4)."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import stat
from threading import Event

from .dispatch import DispatchResult, VerificationDispatchService
from .http_workload import HttpWorkloadPolicy
from .junit import VerificationResultReconciliationService
from .models import (
    ArtifactRecord, ExecutionRecord, TestCaseResult, TestReport, VerificationRun,
)
from .repository import JsonVerificationRepository


@dataclass(frozen=True, slots=True)
class VerificationRunBundle:
    """Persisted records associated with one run, including artifact metadata."""

    run: VerificationRun
    executions: tuple[ExecutionRecord, ...]
    case_results: tuple[TestCaseResult, ...]
    reports: tuple[TestReport, ...]
    artifacts: tuple[ArtifactRecord, ...]


class VerificationRunService:
    """Own the complete dispatch → JUnit reconciliation → retrieval workflow.

    The dispatch service owns workload compilation and executor invocation.
    The reconciliation service owns all terminal run-state decisions. This
    facade deliberately does not infer test outcomes from a process exit code.
    """

    def __init__(
        self,
        *,
        dispatch: VerificationDispatchService,
        reconciliation: VerificationResultReconciliationService,
        repository: JsonVerificationRepository,
        artifact_root: Path | str,
    ) -> None:
        self._dispatch = dispatch
        self._reconciliation = reconciliation
        self._records = repository
        self._artifact_root = Path(artifact_root).resolve(strict=True)
        if not self._artifact_root.is_dir():
            raise NotADirectoryError(str(self._artifact_root))

    def execute(
        self,
        *,
        run_id: str,
        project_id: str,
        revision: str,
        case_ids: tuple[str, ...],
        policy: HttpWorkloadPolicy,
        cancel_event: Event | None = None,
        plan_id: str | None = None, diff_id: str | None = None,
        attempt_number: int | None = None, triggered_by: str | None = None,
        expected_case_fingerprints: dict[str, dict[str, str]] | None = None,
    ) -> VerificationRunBundle:
        """Create, execute, reconcile, and return a complete persisted run."""
        dispatched: DispatchResult = self._dispatch.dispatch(
            run_id=run_id,
            project_id=project_id,
            revision=revision,
            case_ids=case_ids,
            policy=policy,
            cancel_event=cancel_event,
            plan_id=plan_id, diff_id=diff_id,
            attempt_number=attempt_number, triggered_by=triggered_by,
            expected_case_fingerprints=expected_case_fingerprints,
        )
        if dispatched.run.status != "running":
            raise RuntimeError(
                "dispatch must leave the run running until result reconciliation"
            )
        junit = next(
            (item for item in dispatched.artifacts if item.kind == "junit"),
            None,
        )
        self._reconciliation.reconcile(
            run_id=run_id,
            execution_id=dispatched.execution.execution_id,
            junit_artifact_id=junit.artifact_id if junit is not None else None,
        )
        return self.get_run(run_id)

    def get_run(self, run_id: str) -> VerificationRunBundle:
        """Retrieve all persisted structured records for a run."""
        run = self._records.load_run(run_id)
        return VerificationRunBundle(
            run=run,
            executions=self._records.list_executions(run_id),
            case_results=self._records.list_case_results(run_id),
            reports=self._records.list_reports(run_id),
            artifacts=self._records.list_artifacts(run_id),
        )

    def read_artifact(self, artifact_id: str, *, max_bytes: int = 16 * 1024 * 1024) -> bytes:
        """Read a persisted artifact after path, file-type, size, and hash checks."""
        if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or max_bytes < 0:
            raise ValueError("max_bytes must be a non-negative integer")
        artifact = self._records.load_artifact(artifact_id)
        if artifact.size_bytes > max_bytes:
            raise ValueError("artifact exceeds the configured retrieval size limit")

        relative = Path(artifact.relative_path)
        if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
            raise ValueError("artifact path is not a normalized safe relative path")
        target = self._artifact_root / relative
        current = self._artifact_root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ValueError("artifact path must not contain symlinks")
        resolved = target.resolve(strict=True)
        if self._artifact_root not in resolved.parents:
            raise ValueError("artifact path escapes the configured artifact root")

        fd = os.open(resolved, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("artifact must be a regular file")
            if info.st_size != artifact.size_bytes or info.st_size > max_bytes:
                raise ValueError("artifact size does not match its persisted record")
            chunks = []
            remaining = max_bytes + 1
            while remaining:
                chunk = os.read(fd, min(65_536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
        finally:
            os.close(fd)

        if len(data) != artifact.size_bytes:
            raise ValueError("artifact size changed while being read")
        if sha256(data).hexdigest() != artifact.sha256:
            raise ValueError("artifact SHA-256 does not match its persisted record")
        return data
