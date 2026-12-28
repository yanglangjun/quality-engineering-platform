"""Provider-neutral CI status contract for persisted quality-gate decisions."""
from __future__ import annotations

from dataclasses import dataclass

from .quality_gate import QualityGatePolicy
from .repository import JsonVerificationRepository


@dataclass(frozen=True, slots=True)
class CIQualityGateStatus:
    """Immutable CI-facing projection; it never evaluates or mutates a run."""

    project_id: str
    revision: str
    run_id: str
    evaluation_id: str
    policy: QualityGatePolicy
    decision: str
    conclusion: str
    exit_code: int
    evaluated_at: str
    pass_rate: float
    outcome_counts: tuple[tuple[str, int], ...]
    reasons: tuple[str, ...]

    def as_payload(self) -> dict[str, object]:
        """Return a fresh, JSON-serializable, provider-neutral payload."""
        return {
            "schema_version": "1",
            "status": "completed",
            "conclusion": self.conclusion,
            "exit_code": self.exit_code,
            "title": f"Quality gate {self.conclusion}",
            "summary": (
                f"Project {self.project_id}, revision {self.revision}: "
                f"{self.pass_rate:.1%} pass rate; decision={self.decision}."
            ),
            "provenance": {
                "project_id": self.project_id,
                "revision": self.revision,
                "run_id": self.run_id,
                "evaluation_id": self.evaluation_id,
                "evaluated_at": self.evaluated_at,
            },
            "policy": {
                "policy_id": self.policy.policy_id,
                "version": self.policy.version,
                "minimum_pass_rate": self.policy.minimum_pass_rate,
                "max_failed_cases": self.policy.max_failed_cases,
                "max_error_cases": self.policy.max_error_cases,
                "max_skipped_cases": self.policy.max_skipped_cases,
            },
            "metrics": {
                "pass_rate": self.pass_rate,
                "outcome_counts": dict(self.outcome_counts),
                "reasons": list(self.reasons),
            },
        }


class QualityGateStatusService:
    """Translate an existing persisted gate evaluation into a CI status."""

    _MAPPING = {
        "passed": ("success", 0),
        "failed": ("failure", 1),
        "inconclusive": ("neutral", 2),
    }

    def __init__(self, repository: JsonVerificationRepository):
        self._records = repository

    def status(
        self,
        run_id: str,
        *,
        policy: QualityGatePolicy | None = None,
    ) -> CIQualityGateStatus:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must not be empty")
        policy = policy or QualityGatePolicy()
        if not isinstance(policy, QualityGatePolicy):
            raise TypeError("policy must be a QualityGatePolicy")

        run = self._records.load_run(run_id)
        matches = []
        for item in self._records.list_gate_evaluations(run_id):
            if (
                item.policy_id == policy.policy_id
                and item.policy_version == policy.version
                and item.minimum_pass_rate == policy.minimum_pass_rate
                and item.max_failed_cases == policy.max_failed_cases
                and item.max_error_cases == policy.max_error_cases
                and item.max_skipped_cases == policy.max_skipped_cases
            ):
                if (
                    item.run_id != run.run_id
                    or item.project_id != run.project_id
                    or item.revision != run.revision
                ):
                    raise ValueError("quality-gate evaluation provenance does not match its run")
                matches.append(item)
        if not matches:
            raise ValueError("no persisted quality-gate evaluation matches the run and policy")

        evaluation = max(matches, key=lambda item: (item.evaluated_at, item.evaluation_id))
        conclusion, exit_code = self._MAPPING[evaluation.decision]
        return CIQualityGateStatus(
            project_id=run.project_id,
            revision=run.revision,
            run_id=run.run_id,
            evaluation_id=evaluation.evaluation_id,
            policy=policy,
            decision=evaluation.decision,
            conclusion=conclusion,
            exit_code=exit_code,
            evaluated_at=evaluation.evaluated_at.isoformat(),
            pass_rate=evaluation.pass_rate,
            outcome_counts=tuple(sorted(evaluation.counts.items())),
            reasons=evaluation.reasons,
        )
