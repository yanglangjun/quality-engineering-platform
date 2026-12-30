"""Compile approved P4 test assets into a constrained HTTP workload manifest."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any, Mapping
from urllib.parse import quote, urljoin, urlsplit

from api_discovery.test_assets.models import TestCase

_SECRET_REF = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_PATH_PARAM = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")
_HEADER = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_SUPPORTED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}
_SUPPORTED_OPERATORS = {
    "equals", "not_equals", "contains", "not_contains", "exists", "not_exists",
    "greater_than", "greater_than_or_equal", "less_than", "less_than_or_equal",
    "is_true", "is_false",
}
_SUPPORTED_TARGETS = {"status_code", "response_text"}
_JSON_PATH = re.compile(r"^\$(?:\.[A-Za-z0-9_]+|\[\d+\])*$")
_JSON_TARGET = re.compile(r"^json:(?:\$|\$\.[A-Za-z0-9_]+(?:\[\d+\])*(?:\.[A-Za-z0-9_]+(?:\[\d+\])*)*)$")
_HEADER_TARGET = re.compile(r"^header:([!#$%&'*+.^_`|~0-9A-Za-z-]+)$")


@dataclass(frozen=True, slots=True)
class HttpWorkloadPolicy:
    """Execution policy supplied by the platform, never by a TestCase."""
    base_url: str
    allowed_hosts: tuple[str, ...]
    request_timeout_seconds: float = 10.0
    max_request_bytes: int = 1_048_576
    max_response_bytes: int = 1_048_576
    max_cases: int = 100
    allow_redirects: bool = False

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("base_url must be an absolute HTTP(S) URL without credentials")
        if parsed.query or parsed.fragment:
            raise ValueError("base_url cannot contain query or fragment")
        if self.allow_redirects is not False:
            raise ValueError("redirects are disabled in this increment")
        if not self.allowed_hosts or any(not isinstance(h, str) or not h.strip() for h in self.allowed_hosts):
            raise ValueError("allowed_hosts must contain at least one host")
        normalized = tuple(sorted({h.lower().rstrip(".") for h in self.allowed_hosts}))
        if parsed.hostname.lower().rstrip(".") not in normalized:
            raise ValueError("base_url host must be included in allowed_hosts")
        if not isinstance(self.request_timeout_seconds, (int, float)) or isinstance(self.request_timeout_seconds, bool) or not 0 < self.request_timeout_seconds <= 120:
            raise ValueError("request_timeout_seconds must be > 0 and <= 120")
        for name in ("max_request_bytes", "max_response_bytes", "max_cases"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if self.max_cases > 1000:
            raise ValueError("max_cases cannot exceed 1000")
        object.__setattr__(self, "allowed_hosts", normalized)


def _json_value(value: Any, name: str, *, max_bytes: int | None = None) -> None:
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be finite JSON data") from exc
    if max_bytes is not None and len(encoded.encode("utf-8")) > max_bytes:
        raise ValueError(f"{name} exceeds configured limit of {max_bytes} bytes")


def _safe_url(raw: str, policy: HttpWorkloadPolicy) -> str:
    if not isinstance(raw, str) or not raw or any(ord(ch) < 32 for ch in raw) or "\\" in raw:
        raise ValueError("request URL must be a non-empty control-character-free URL")
    parsed = urlsplit(raw)
    if parsed.scheme or parsed.netloc:
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("absolute request URL must be HTTP(S) without credentials")
        if parsed.hostname.lower().rstrip(".") not in policy.allowed_hosts:
            raise ValueError("request URL host is not allowlisted")
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError("request URL port is invalid")
        target = raw
    else:
        if raw.startswith("//") or parsed.fragment:
            raise ValueError("request URL must be a relative path without network-path or fragment")
        target = urljoin(policy.base_url.rstrip("/") + "/", raw.lstrip("/"))
    final = urlsplit(target)
    if final.scheme not in {"http", "https"} or final.hostname is None:
        raise ValueError("request URL must resolve to an HTTP(S) URL")
    if final.hostname.lower().rstrip(".") not in policy.allowed_hosts:
        raise ValueError("request URL host is not allowlisted")
    if final.username or final.password:
        raise ValueError("request URL credentials are forbidden")
    return target


def _resolve_path(path: Any, test_data: Mapping[str, Any]) -> str:
    if not isinstance(path, str) or not path:
        raise ValueError("http_request step requires a non-empty path or url")
    params = test_data.get("path_params", {})
    if not isinstance(params, dict):
        raise ValueError("test_data.path_params must be an object")
    names = set(_PATH_PARAM.findall(path))
    if names - set(params):
        raise ValueError(f"missing path parameters: {', '.join(sorted(names - set(params)))}")
    for name in names:
        value = params[name]
        if not isinstance(value, (str, int)) or isinstance(value, bool):
            raise ValueError(f"path parameter {name} must be a string or integer")
        path = path.replace("{" + name + "}", quote(str(value), safe=""))
    if "{" in path or "}" in path:
        raise ValueError("unresolved path template parameter")
    return path


def _compile_headers(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("headers must be an object")
    result: dict[str, Any] = {}
    for name, value in raw.items():
        if not isinstance(name, str) or not _HEADER.fullmatch(name):
            raise ValueError("invalid HTTP header name")
        if name.lower() in {"host", "content-length", "connection", "transfer-encoding"}:
            raise ValueError(f"header {name} is controlled by the HTTP client")
        if isinstance(value, dict) and set(value) == {"secret_env"}:
            secret = value["secret_env"]
            if not isinstance(secret, str) or not _SECRET_REF.fullmatch(secret):
                raise ValueError(f"header {name} has an invalid secret_env reference")
            result[name] = {"secret_env": secret}
        elif isinstance(value, str) and not any(c in value for c in "\r\n\x00"):
            result[name] = value
        else:
            raise ValueError(f"header {name} must be a string or a secret_env reference")
    return result


def _compile_assertion(assertion) -> dict[str, Any]:
    target = assertion.actual.strip()
    if target in _SUPPORTED_TARGETS:
        normalized = target
    elif target == "$" or (target.startswith("$.") and _JSON_PATH.fullmatch(target)):
        normalized = "json:" + target
    elif _JSON_TARGET.fullmatch(target) or _HEADER_TARGET.fullmatch(target):
        normalized = target
    else:
        raise ValueError(f"unsupported assertion target: {target}")
    if assertion.operator not in _SUPPORTED_OPERATORS:
        raise ValueError(f"unsupported assertion operator: {assertion.operator}")
    if assertion.operator in {"exists", "not_exists", "is_true", "is_false"}:
        if assertion.expected is not None:
            raise ValueError(f"{assertion.operator} assertion must not define expected")
        expected = None
    else:
        _json_value(assertion.expected, f"assertion {assertion.assertion_id} expected")
        expected = assertion.expected
    return {
        "assertion_id": assertion.assertion_id,
        "target": normalized,
        "operator": assertion.operator,
        "expected": expected,
        "message": assertion.message or assertion.assertion_id,
    }


class HttpWorkloadBuilder:
    """Validate approved TestCases and emit data-only manifests for the fixed runner."""

    def build(self, *, run_id: str, project_id: str, revision: str,
              cases: tuple[TestCase, ...], policy: HttpWorkloadPolicy) -> dict[str, Any]:
        if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", run_id):
            raise ValueError("run_id must be a safe identifier")
        if not isinstance(project_id, str) or not project_id.strip() or not isinstance(revision, str) or not revision.strip():
            raise ValueError("project_id and revision must not be empty")
        if not cases or len(cases) > policy.max_cases:
            raise ValueError("case count must be within the configured limit")
        if len({case.case_id for case in cases}) != len(cases):
            raise ValueError("case IDs must be unique")
        compiled = []
        for case in sorted(cases, key=lambda item: item.case_id):
            if case.project_id != project_id:
                raise ValueError(f"case {case.case_id} belongs to a different project")
            if case.status != "approved":
                raise ValueError(f"case {case.case_id} is not approved")
            if case.revision_refs and revision not in case.revision_refs:
                raise ValueError(f"case {case.case_id} is not approved for revision {revision}")
            if not case.assertions:
                raise ValueError(f"case {case.case_id} has no assertions")
            steps = []
            for step in case.steps:
                if step.kind != "http_request":
                    raise ValueError(f"unsupported step kind {step.kind!r} in case {case.case_id}")
                config = step.config
                method = config.get("method")
                if not isinstance(method, str) or method.upper() not in _SUPPORTED_METHODS:
                    raise ValueError(f"case {case.case_id} has unsupported HTTP method")
                method = method.upper()
                raw_url = config.get("url", config.get("path"))
                path = _resolve_path(raw_url, case.test_data)
                url = _safe_url(path, policy)
                headers = _compile_headers(config.get("headers"))
                body = config.get("json", config.get("body"))
                if body is not None:
                    _json_value(body, f"case {case.case_id} request body", max_bytes=policy.max_request_bytes)
                timeout = config.get("timeout_seconds", policy.request_timeout_seconds)
                if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 < timeout <= policy.request_timeout_seconds:
                    raise ValueError(f"case {case.case_id} request timeout exceeds policy")
                steps.append({
                    "step_id": step.step_id, "method": method, "url": url,
                    "headers": headers, "json": body, "timeout_seconds": timeout,
                })
            if len(steps) != 1:
                raise ValueError(f"case {case.case_id} must contain exactly one http_request step in this increment")
            compiled.append({
                "case_id": case.case_id,
                "test_id": f"{run_id}::{case.case_id}",
                "name": case.name,
                "steps": steps,
                "assertions": [_compile_assertion(a) for a in case.assertions],
            })
        manifest = {
            "format_version": 1, "run_id": run_id, "project_id": project_id,
            "revision": revision, "base_url": policy.base_url,
            "allowed_hosts": list(policy.allowed_hosts),
            "max_request_bytes": policy.max_request_bytes,
            "max_response_bytes": policy.max_response_bytes,
            "allow_redirects": False,
            "cases": compiled,
        }
        _json_value(manifest, "workload manifest", max_bytes=min(64 * 1024 * 1024, policy.max_request_bytes * policy.max_cases + 1_048_576))
        return manifest


def render_manifest(manifest: Mapping[str, Any]) -> str:
    """Serialize only validated data; never interpolates test data into source code."""
    _json_value(dict(manifest), "workload manifest")
    return json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
