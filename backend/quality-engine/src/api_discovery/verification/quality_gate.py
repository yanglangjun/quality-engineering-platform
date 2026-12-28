"""Deterministic quality-gate evaluation over persisted verification evidence."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import re

from .models import QualityGateEvaluation
from .repository import JsonVerificationRepository, VerificationRecordConflictError


@dataclass(frozen=True, slots=True)
class QualityGatePolicy:
    policy_id: str = "default"
    version: str = "1"
    minimum_pass_rate: float = 1.0
    max_failed_cases: int = 0
    max_error_cases: int = 0
    max_skipped_cases: int = 0

    def __post_init__(self):
        if not isinstance(self.policy_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", self.policy_id):
            raise ValueError("policy_id must be a safe 1-64 character identifier")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("policy version must not be empty")
        if isinstance(self.minimum_pass_rate, bool) or not isinstance(self.minimum_pass_rate, (int, float)) or not math.isfinite(self.minimum_pass_rate) or not 0 <= self.minimum_pass_rate <= 1:
            raise ValueError("minimum_pass_rate must be between 0 and 1")
        for name in ("max_failed_cases", "max_error_cases", "max_skipped_cases"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


class QualityGateService:
    """Evaluate only persisted run, report, and testcase records; never process exit codes."""

    def __init__(self, repository: JsonVerificationRepository):
        self._records = repository

    def evaluate(self, run_id: str, policy: QualityGatePolicy | None = None) -> QualityGateEvaluation:
        policy = policy or QualityGatePolicy()
        run = self._records.load_run(run_id)
        results = self._records.list_case_results(run_id)
        reports = self._records.list_reports(run_id)
        counts: dict[str, int] = {}
        for result in results:
            counts[result.outcome] = counts.get(result.outcome, 0) + 1

        reasons: list[str] = []
        decision = "inconclusive"
        complete = (
            len(results) == len(run.case_ids)
            and {item.case_id for item in results} == set(run.case_ids)
        )
        report_valid = len(reports) == 1 and run.report_id == reports[0].report_id
        if report_valid:
            report = reports[0]
            try:
                artifact = self._records.load_artifact(report.source_artifact_id)
                report_valid = artifact.run_id == run_id and artifact.kind == "junit"
            except (FileNotFoundError, ValueError):
                report_valid = False
            report_counts = {key: value for key, value in report.counts.items() if value}
            actual_counts = {key: value for key, value in counts.items() if value}
            report_valid = report_valid and report_counts == actual_counts

        if not complete:
            reasons.append("case_results_incomplete")
        if not report_valid:
            reasons.append("validated_report_missing_or_inconsistent")
        if run.status != "completed" and not (
            run.status == "failed" and counts.get("failed", 0) > 0
        ):
            reasons.append("run_did_not_complete_normally")
        if counts.get("unknown", 0):
            reasons.append("unknown_case_outcomes_present")

        blocking_reasons = {
            "case_results_incomplete",
            "validated_report_missing_or_inconsistent",
            "run_did_not_complete_normally",
            "unknown_case_outcomes_present",
        }
        if complete and report_valid and not blocking_reasons.intersection(reasons):
            violations = []
            if counts.get("failed", 0) > policy.max_failed_cases:
                violations.append("failed_cases_exceed_limit")
            if counts.get("error", 0) > policy.max_error_cases:
                violations.append("error_cases_exceed_limit")
            if counts.get("skipped", 0) > policy.max_skipped_cases:
                violations.append("skipped_cases_exceed_limit")
            pass_rate = counts.get("passed", 0) / len(run.case_ids)
            if pass_rate < policy.minimum_pass_rate:
                violations.append("pass_rate_below_minimum")
            if run.status == "failed" and not counts.get("failed", 0):
                reasons.append("run_failed_without_failed_case")
            elif violations:
                decision = "failed"
                reasons.extend(violations)
            else:
                decision = "passed"
                reasons.append("all_policy_conditions_met")

        pass_rate = counts.get("passed", 0) / len(run.case_ids) if run.case_ids else 0.0
        policy_data = {
            "policy_id": policy.policy_id,
            "version": policy.version,
            "minimum_pass_rate": policy.minimum_pass_rate,
            "max_failed_cases": policy.max_failed_cases,
            "max_error_cases": policy.max_error_cases,
            "max_skipped_cases": policy.max_skipped_cases,
        }
        digest = sha256(json.dumps(
            [run_id, run.updated_at.isoformat(), policy_data],
            sort_keys=True,
            separators=(",", ":"),
        ).encode()).hexdigest()[:24]
        evaluation = QualityGateEvaluation(
            evaluation_id=f"gate-{digest}",
            run_id=run_id,
            project_id=run.project_id,
            revision=run.revision,
            policy_id=policy.policy_id,
            policy_version=policy.version,
            decision=decision,
            selected_case_count=len(run.case_ids),
            evaluated_case_count=len(results),
            counts=counts,
            pass_rate=pass_rate,
            minimum_pass_rate=policy.minimum_pass_rate,
            max_failed_cases=policy.max_failed_cases,
            max_error_cases=policy.max_error_cases,
            max_skipped_cases=policy.max_skipped_cases,
            reasons=tuple(reasons or ["all_policy_conditions_met"]),
            evaluated_at=run.updated_at,
        )
        try:
            self._records.save_gate_evaluation(evaluation)
        except VerificationRecordConflictError:
            existing = self._records.load_gate_evaluation(evaluation.evaluation_id)
            if existing != evaluation:
                raise
            return existing
        return evaluation
