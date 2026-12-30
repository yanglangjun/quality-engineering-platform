"""Read-only quality history and revision comparison over persisted gate decisions."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .models import QualityGateEvaluation
from .quality_gate import QualityGatePolicy
from .repository import JsonVerificationRepository


@dataclass(frozen=True, slots=True)
class QualityHistoryEntry:
    evaluation_id: str
    run_id: str
    project_id: str
    revision: str
    policy_id: str
    policy_version: str
    decision: str
    evaluated_at: datetime
    policy: QualityGatePolicy
    selected_case_count: int
    evaluated_case_count: int
    counts: tuple[tuple[str, int], ...]
    pass_rate: float


@dataclass(frozen=True, slots=True)
class RevisionQualityComparison:
    project_id: str
    policy_id: str
    policy_version: str
    policy: QualityGatePolicy
    base: QualityHistoryEntry
    target: QualityHistoryEntry
    pass_rate_delta: float
    decision_changed: bool
    count_deltas: tuple[tuple[str, int], ...]
    regressed_case_ids: tuple[str, ...]
    improved_case_ids: tuple[str, ...]
    compared_case_count: int


class QualityHistoryService:
    """Build deterministic history views from immutable persisted gate evaluations."""

    def __init__(self, repository: JsonVerificationRepository):
        self._records = repository

    @staticmethod
    def _entry(item: QualityGateEvaluation) -> QualityHistoryEntry:
        return QualityHistoryEntry(
            evaluation_id=item.evaluation_id,
            run_id=item.run_id,
            project_id=item.project_id,
            revision=item.revision,
            policy_id=item.policy_id,
            policy_version=item.policy_version,
            decision=item.decision,
            evaluated_at=item.evaluated_at,
            policy=QualityGatePolicy(
                policy_id=item.policy_id, version=item.policy_version,
                minimum_pass_rate=item.minimum_pass_rate,
                max_failed_cases=item.max_failed_cases,
                max_error_cases=item.max_error_cases,
                max_skipped_cases=item.max_skipped_cases,
            ),
            selected_case_count=item.selected_case_count,
            evaluated_case_count=item.evaluated_case_count,
            counts=tuple(sorted(item.counts.items())),
            pass_rate=item.pass_rate,
        )

    def history(
        self,
        project_id: str,
        *,
        policy: QualityGatePolicy | None = None,
        limit: int = 50,
    ) -> tuple[QualityHistoryEntry, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        policy = policy or QualityGatePolicy()
        if not isinstance(policy, QualityGatePolicy):
            raise TypeError("policy must be a QualityGatePolicy")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer")

        latest_by_run: dict[str, QualityGateEvaluation] = {}
        for run in self._records.list_runs(project_id):
            matches = [
                item for item in self._records.list_gate_evaluations(run.run_id)
                if (
                    item.policy_id == policy.policy_id
                    and item.policy_version == policy.version
                    and item.minimum_pass_rate == policy.minimum_pass_rate
                    and item.max_failed_cases == policy.max_failed_cases
                    and item.max_error_cases == policy.max_error_cases
                    and item.max_skipped_cases == policy.max_skipped_cases
                )
            ]
            if matches:
                latest_by_run[run.run_id] = max(
                    matches, key=lambda item: (item.evaluated_at, item.evaluation_id)
                )
        entries = [self._entry(item) for item in latest_by_run.values()]
        entries.sort(key=lambda item: (item.evaluated_at, item.run_id), reverse=True)
        return tuple(entries[:limit])

    def compare_revisions(
        self,
        project_id: str,
        base_revision: str,
        target_revision: str,
        *,
        policy: QualityGatePolicy | None = None,
    ) -> RevisionQualityComparison:
        if not isinstance(base_revision, str) or not base_revision.strip():
            raise ValueError("base_revision must not be empty")
        if not isinstance(target_revision, str) or not target_revision.strip():
            raise ValueError("target_revision must not be empty")
        if base_revision == target_revision:
            raise ValueError("base_revision and target_revision must differ")

        policy = policy or QualityGatePolicy()
        entries = self.history(
            project_id, policy=policy, limit=2_147_483_647,
        )
        def latest(revision: str) -> QualityHistoryEntry:
            candidates = [item for item in entries if item.revision == revision]
            if not candidates:
                raise ValueError(f"no quality-gate history for revision: {revision}")
            return max(candidates, key=lambda item: (item.evaluated_at, item.run_id))

        base = latest(base_revision)
        target = latest(target_revision)
        base_counts = dict(base.counts)
        target_counts = dict(target.counts)
        outcomes = sorted(set(base_counts) | set(target_counts))
        count_deltas = tuple(
            (outcome, target_counts.get(outcome, 0) - base_counts.get(outcome, 0))
            for outcome in outcomes
        )

        base_results = {
            item.case_id: item.outcome
            for item in self._records.list_case_results(base.run_id)
        }
        target_results = {
            item.case_id: item.outcome
            for item in self._records.list_case_results(target.run_id)
        }
        common = sorted(set(base_results) & set(target_results))
        regressed = tuple(
            case_id for case_id in common
            if base_results[case_id] == "passed" and target_results[case_id] != "passed"
        )
        improved = tuple(
            case_id for case_id in common
            if base_results[case_id] != "passed" and target_results[case_id] == "passed"
        )
        return RevisionQualityComparison(
            project_id=project_id,
            policy_id=policy.policy_id,
            policy_version=policy.version,
            policy=policy,
            base=base,
            target=target,
            pass_rate_delta=target.pass_rate - base.pass_rate,
            decision_changed=base.decision != target.decision,
            count_deltas=count_deltas,
            regressed_case_ids=regressed,
            improved_case_ids=improved,
            compared_case_count=len(common),
        )
