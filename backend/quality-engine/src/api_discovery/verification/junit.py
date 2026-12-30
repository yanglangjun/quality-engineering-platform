"""Hardened JUnit parsing and deterministic outcome reconciliation (P5.3.3)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import xml.etree.ElementTree as ET

from api_discovery.execution.models import ExecutionStatus
from .models import ArtifactRecord, TestCaseResult, TestReport, VerificationRun
from .repository import JsonVerificationRepository

PARSER_VERSION = "1.0"
MAX_REPORT_BYTES = 16 * 1024 * 1024
MAX_ELEMENTS = 100_000
MAX_DEPTH = 64
MAX_CASES = 10_000
MAX_TEXT_CHARS = 1_000_000
MAX_FAILURE_CHARS = 16_384
MAX_DIAGNOSTIC_CHARS = 4_000
_FORBIDDEN_DECLARATION = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_DURATION = re.compile(r"^(?:0|[0-9]+)(?:\.[0-9]+)?$")


class JUnitReportError(ValueError):
    """The report is unsafe, malformed, or outside the supported JUnit subset."""


@dataclass(frozen=True, slots=True)
class ParsedCase:
    case_id: str
    outcome: str
    duration_seconds: float
    message: str | None
    traceback: str | None
    report_identity: str


@dataclass(frozen=True, slots=True)
class JUnitParseResult:
    cases: tuple[ParsedCase, ...]
    diagnostics: tuple[str, ...]
    structurally_valid: bool
    testcase_count: int


def _tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _text(element: ET.Element) -> str | None:
    value = "".join(element.itertext())
    if not value:
        return None
    return value[:MAX_FAILURE_CHARS] + ("…[truncated]" if len(value) > MAX_FAILURE_CHARS else "")


def _suite_testcases(suite: ET.Element):
    """Yield testcase elements owned by this suite, excluding nested suites."""
    stack = list(reversed(list(suite)))
    while stack:
        node = stack.pop()
        kind = _tag(node)
        if kind == "testsuite":
            continue
        if kind == "testcase":
            yield node
        else:
            stack.extend(reversed(list(node)))


class JUnitParser:
    """Parse JUnit as untrusted data and map only exact run-manifest identities."""

    def parse(self, data: bytes, *, run_id: str, case_ids: tuple[str, ...]) -> JUnitParseResult:
        if not isinstance(data, bytes) or not data:
            raise JUnitReportError("JUnit report must be non-empty bytes")
        if len(data) > MAX_REPORT_BYTES:
            raise JUnitReportError("JUnit report exceeds the 16 MiB limit")
        # XML 1.0 forbids NUL characters. Reject NUL bytes before decoding:
        # UTF-16/UTF-32 without a BOM can otherwise decode as UTF-8 containing
        # interleaved NULs, which Expat may silently discard while parsing.
        if b"\x00" in data:
            raise JUnitReportError("JUnit XML must use UTF-8 encoding without NUL bytes")
        try:
            xml_text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise JUnitReportError("JUnit XML must use UTF-8 encoding") from exc
        if _FORBIDDEN_DECLARATION.search(xml_text):
            raise JUnitReportError("DOCTYPE and ENTITY declarations are forbidden")
        try:
            root = ET.fromstring(xml_text)
        except (ET.ParseError, ValueError, RecursionError) as exc:
            raise JUnitReportError("JUnit XML is malformed or unsupported") from exc

        count = 0
        stack = [(root, 1)]
        while stack:
            element, depth = stack.pop()
            count += 1
            if count > MAX_ELEMENTS:
                raise JUnitReportError("JUnit XML exceeds the element-count limit")
            if depth > MAX_DEPTH:
                raise JUnitReportError("JUnit XML exceeds the nesting-depth limit")
            if len(element.attrib) > 64:
                raise JUnitReportError("JUnit XML element has too many attributes")
            if any(len(k) + len(v) > 16_384 for k, v in element.attrib.items()):
                raise JUnitReportError("JUnit XML attribute exceeds the size limit")
            if len(element.text or "") + len(element.tail or "") > MAX_TEXT_CHARS:
                raise JUnitReportError("JUnit XML text node exceeds the size limit")
            stack.extend((child, depth + 1) for child in list(element))

        diagnostics: list[str] = []
        global_integrity_error = False
        if _tag(root) == "testsuite":
            suites = [root]
        elif _tag(root) == "testsuites":
            if any(_tag(child) == "error" for child in list(root)):
                diagnostics.append("testsuites-level error element is present")
                global_integrity_error = True
            suites = [node for node in root.iter() if _tag(node) == "testsuite"]
            if not suites:
                raise JUnitReportError("testsuites root contains no testsuite")
        else:
            raise JUnitReportError("JUnit root must be testsuite or testsuites")

        if not case_ids or len(case_ids) != len(set(case_ids)) or len(case_ids) > MAX_CASES:
            raise ValueError("case_ids must be non-empty, unique, and within the parser limit")

        matches: dict[str, list[ParsedCase]] = {case_id: [] for case_id in case_ids}
        total = 0
        for suite in suites:
            if any(_tag(child) == "error" for child in list(suite)):
                diagnostics.append("suite-level error element is present")
                global_integrity_error = True
            suite_cases = list(_suite_testcases(suite))
            for testcase in suite_cases:
                total += 1
                if total > MAX_CASES:
                    raise JUnitReportError("JUnit report exceeds the testcase-count limit")
                name = testcase.attrib.get("name", "")
                token = name[name.find("[") + 1:-1] if "[" in name and name.endswith("]") else ""
                prefix = run_id + "::"
                if not token.startswith(prefix):
                    diagnostics.append("JUnit testcase identity is not present in the run manifest")
                    continue
                case_id = token[len(prefix):]
                if case_id not in matches or token != f"{run_id}::{case_id}":
                    diagnostics.append("JUnit testcase identity is unknown to the run manifest")
                    continue
                raw_duration = testcase.attrib.get("time", "0")
                if len(raw_duration) > 32 or not _DURATION.fullmatch(raw_duration):
                    diagnostics.append(f"invalid duration for testcase {case_id}")
                    continue
                duration = float(raw_duration)
                markers = [(child, _tag(child)) for child in list(testcase)
                           if _tag(child) in {"failure", "error", "skipped"}]
                kinds = [kind for _, kind in markers]
                message = (markers[0][0].attrib.get("message") or _text(markers[0][0])) if markers else None
                trace = _text(markers[0][0]) if markers else None
                if len(markers) > 1:
                    outcome = "unknown"
                    diagnostics.append(f"testcase {case_id} has conflicting outcome elements")
                elif "error" in kinds:
                    outcome = "error"
                elif "failure" in kinds:
                    outcome = "failed"
                elif "skipped" in kinds:
                    outcome = "skipped"
                else:
                    outcome = "passed"
                matches[case_id].append(ParsedCase(case_id, outcome, duration, message, trace, token))

        cases = []
        for case_id in case_ids:
            found = matches[case_id]
            if len(found) == 1:
                cases.append(found[0])
            elif not found:
                diagnostics.append(f"missing JUnit testcase for selected case {case_id}")
                cases.append(ParsedCase(case_id, "unknown", 0.0, "JUnit testcase is missing",
                                        None, f"{run_id}::{case_id}"))
            else:
                diagnostics.append(f"duplicate JUnit testcase identity for selected case {case_id}")
                cases.append(ParsedCase(case_id, "unknown", 0.0, "JUnit testcase identity is duplicated",
                                        None, f"{run_id}::{case_id}"))

        def _counts(nodes):
            return {
                "tests": len(nodes),
                "failures": sum(any(_tag(child) == "failure" for child in list(case)) for case in nodes),
                "errors": sum(any(_tag(child) == "error" for child in list(case)) for case in nodes),
                "skipped": sum(any(_tag(child) == "skipped" for child in list(case)) for case in nodes),
            }

        for suite in suites:
            for attr, actual in _counts(list(_suite_testcases(suite))).items():
                raw = suite.attrib.get(attr)
                if raw is not None and (not raw.isdigit() or int(raw) != actual):
                    diagnostics.append(f"JUnit suite {attr} count is inconsistent")
                    global_integrity_error = True
        if _tag(root) == "testsuites":
            all_cases = [case for suite in suites for case in _suite_testcases(suite)]
            for attr, actual in _counts(all_cases).items():
                raw = root.attrib.get(attr)
                if raw is not None and (not raw.isdigit() or int(raw) != actual):
                    diagnostics.append(f"JUnit testsuites {attr} count is inconsistent")
                    global_integrity_error = True

        if global_integrity_error:
            cases = [ParsedCase(item.case_id, "unknown", item.duration_seconds,
                                "JUnit suite integrity is inconsistent", item.traceback,
                                item.report_identity) for item in cases]
        unique_diagnostics = tuple(dict.fromkeys(diagnostics))
        return JUnitParseResult(tuple(cases), unique_diagnostics, not unique_diagnostics, total)


class VerificationResultReconciliationService:
    """Validate the persisted JUnit artifact, store case outcomes, and close the run."""

    def __init__(self, *, repository: JsonVerificationRepository,
                 artifact_root: Path | str, parser: JUnitParser | None = None):
        self._records = repository
        self._artifact_root = Path(artifact_root).resolve(strict=True)
        if not self._artifact_root.is_dir():
            raise NotADirectoryError(str(self._artifact_root))
        self._parser = parser or JUnitParser()

    def _read_artifact(self, artifact: ArtifactRecord) -> bytes:
        target = self._artifact_root / artifact.relative_path
        current = self._artifact_root
        for part in Path(artifact.relative_path).parts:
            current = current / part
            if current.is_symlink():
                raise JUnitReportError("JUnit artifact path must not contain symlinks")
        resolved = target.resolve(strict=True)
        if self._artifact_root not in resolved.parents:
            raise JUnitReportError("JUnit artifact path escapes artifact root")
        fd = os.open(resolved, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise JUnitReportError("JUnit artifact must be a regular file")
            if info.st_size != artifact.size_bytes or info.st_size > MAX_REPORT_BYTES:
                raise JUnitReportError("JUnit artifact size mismatch or report exceeds limit")
            chunks = []
            remaining = MAX_REPORT_BYTES + 1
            while remaining:
                chunk = os.read(fd, min(65_536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
        finally:
            os.close(fd)
        if len(data) != artifact.size_bytes or sha256(data).hexdigest() != artifact.sha256:
            raise JUnitReportError("JUnit artifact integrity check failed")
        return data

    @staticmethod
    def _result_id(run_id: str, case_id: str) -> str:
        return "result-" + sha256(f"{run_id}\0{case_id}".encode()).hexdigest()[:48]

    def reconcile(self, *, run_id: str, execution_id: str,
                  junit_artifact_id: str | None) -> VerificationRun:
        run = self._records.load_run(run_id)
        if run.status != "running" or run.execution_id != execution_id:
            raise ValueError("reconciliation requires the matching running verification run")
        execution = self._records.load_execution(execution_id)
        if execution.run_id != run_id:
            raise ValueError("execution belongs to a different verification run")

        artifact = None
        parsed = None
        parse_error = None
        if junit_artifact_id is None:
            parse_error = "JUnit report artifact is missing"
        else:
            artifact = self._records.load_artifact(junit_artifact_id)
            if artifact.run_id != run_id or artifact.kind != "junit":
                raise ValueError("JUnit artifact does not belong to this run")
            try:
                parsed = self._parser.parse(
                    self._read_artifact(artifact), run_id=run_id, case_ids=run.case_ids,
                )
            except (OSError, ValueError) as exc:
                parse_error = str(exc)

        if parsed is None:
            diagnostics = (parse_error or "JUnit report could not be parsed",)
            cases = tuple(ParsedCase(
                case_id, "unknown", 0.0,
                "JUnit outcome is unknown because the report is unavailable or invalid",
                None, f"{run_id}::{case_id}",
            ) for case_id in run.case_ids)
            valid = False
        else:
            diagnostics, cases, valid = parsed.diagnostics, parsed.cases, parsed.structurally_valid

        existing_results = {item.case_id: item for item in self._records.list_case_results(run_id)}
        for item in cases:
            candidate = TestCaseResult(
                result_id=self._result_id(run_id, item.case_id),
                run_id=run_id, case_id=item.case_id, outcome=item.outcome,
                duration_seconds=item.duration_seconds, message=item.message,
                traceback=item.traceback, report_identity=item.report_identity,
            )
            existing = existing_results.get(item.case_id)
            if existing is not None:
                if existing != candidate:
                    raise ValueError(f"conflicting partial reconciliation result for case {item.case_id}")
                continue
            self._records.save_case_result(candidate)

        report = None
        if artifact is not None:
            counts: dict[str, int] = {}
            for item in cases:
                counts[item.outcome] = counts.get(item.outcome, 0) + 1
            report = TestReport(
                report_id="report-" + sha256(run_id.encode()).hexdigest()[:48],
                run_id=run_id, source_artifact_id=artifact.artifact_id,
                parser_version=PARSER_VERSION, counts=counts,
                suite_diagnostics=tuple(d[:MAX_DIAGNOSTIC_CHARS] for d in diagnostics),
                parsed_at=datetime.now(timezone.utc),
            )
            existing_reports = {item.report_id: item for item in self._records.list_reports(run_id)}
            existing_report = existing_reports.get(report.report_id)
            if existing_report is None:
                self._records.save_report(report)
            else:
                if (
                    existing_report.source_artifact_id != report.source_artifact_id
                    or existing_report.parser_version != report.parser_version
                    or existing_report.counts != report.counts
                    or existing_report.suite_diagnostics != report.suite_diagnostics
                ):
                    raise ValueError("conflicting partial reconciliation report")
                report = existing_report

        outcomes = {item.outcome for item in cases}
        if execution.process_status is ExecutionStatus.TIMED_OUT:
            status = "timed_out"
        elif execution.process_status is ExecutionStatus.CANCELLED:
            status = "cancelled"
        elif not valid:
            status = "error"
        elif execution.process_status is ExecutionStatus.FAILED:
            status = "failed" if "failed" in outcomes else "error"
        elif execution.process_status is ExecutionStatus.ERROR:
            status = "error"
        elif "failed" in outcomes:
            status = "failed"
        elif "error" in outcomes or "unknown" in outcomes:
            status = "error"
        else:
            status = "completed"

        finished = max(
            datetime.now(timezone.utc),
            run.started_at + timedelta(microseconds=1),
            run.updated_at + timedelta(microseconds=1),
        )
        terminal = VerificationRun(
            run_id=run.run_id, project_id=run.project_id, revision=run.revision,
            case_ids=run.case_ids, status=status, created_at=run.created_at,
            started_at=run.started_at, finished_at=finished,
            execution_id=run.execution_id, report_id=report.report_id if report else None,
            diagnostics=tuple(d[:MAX_DIAGNOSTIC_CHARS] for d in diagnostics),
            updated_at=finished,
            plan_id=run.plan_id, diff_id=run.diff_id,
            attempt_number=run.attempt_number, triggered_by=run.triggered_by,
        )
        self._records.save_run(terminal, expected_updated_at=run.updated_at)
        return terminal
