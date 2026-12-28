"""Fixed pytest runner for P5.3.2 HTTP workload manifests.

The manifest is data, not executable Python. This runner intentionally uses only
the Python standard library for HTTP and JSON-path subset evaluation.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

import pytest


MANIFEST = Path(os.environ["QE_MANIFEST_PATH"])
_MISSING = object()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _json_path(value, path):
    if path == "$":
        return value
    current = value
    tokens = re.findall(r"\.([A-Za-z0-9_]+)|\[(\d+)\]", path[1:])
    consumed = "".join(("." + a if a else "[" + b + "]") for a, b in tokens)
    if consumed != path[1:]:
        raise AssertionError("unsupported JSON path syntax")
    for key, index in tokens:
        if key:
            if not isinstance(current, dict) or key not in current:
                return _MISSING
            current = current[key]
        else:
            if not isinstance(current, list) or int(index) >= len(current):
                return _MISSING
            current = current[int(index)]
    return current


def _actual(response, target):
    if target == "status_code":
        return response["status"]
    if target == "response_text":
        return response["text"]
    if target.startswith("header:"):
        return response["headers"].get(target[7:].lower())
    if target.startswith("json:"):
        if response["json_error"]:
            raise AssertionError("response is not valid JSON")
        return _json_path(response["json"], target[5:])
    raise AssertionError("unsupported assertion target")


def _assert(actual, operator, expected, message):
    if operator == "exists":
        ok = actual is not _MISSING and actual is not None
    elif operator == "not_exists":
        ok = actual is _MISSING or actual is None
    elif actual is _MISSING:
        ok = False
    else:
        try:
            if operator == "equals": ok = actual == expected
            elif operator == "not_equals": ok = actual != expected
            elif operator == "contains": ok = expected in actual
            elif operator == "not_contains": ok = expected not in actual
            elif operator == "greater_than": ok = actual > expected
            elif operator == "greater_than_or_equal": ok = actual >= expected
            elif operator == "less_than": ok = actual < expected
            elif operator == "less_than_or_equal": ok = actual <= expected
            elif operator == "is_true": ok = actual is True
            elif operator == "is_false": ok = actual is False
            else: raise AssertionError("unsupported assertion operator")
        except (TypeError, ValueError) as exc:
            raise AssertionError(f"{message}: incompatible actual value type for {operator}") from exc
    actual_display = "<missing>" if actual is _MISSING else repr(actual)
    assert ok, f"{message}: actual={actual_display}, operator={operator}, expected={expected!r}"


def _request(step, manifest):
    headers = {}
    for name, value in step["headers"].items():
        if isinstance(value, dict) and set(value) == {"secret_env"}:
            secret_name = value["secret_env"]
            if secret_name not in os.environ:
                raise AssertionError(f"required secret environment variable is missing: {secret_name}")
            value = os.environ[secret_name]
        headers[name] = value
    body = step["json"]
    data = None if body is None else json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if data is not None and len(data) > manifest["max_request_bytes"]:
        raise AssertionError("request body exceeds runner limit")
    parsed = urllib.parse.urlsplit(step["url"])
    hostname = parsed.hostname.lower().rstrip(".") if parsed.hostname else None
    if parsed.scheme not in {"http", "https"} or hostname not in manifest["allowed_hosts"] or parsed.username or parsed.password:
        raise AssertionError("request URL violates the manifest host policy")
    request = urllib.request.Request(step["url"], data=data, headers=headers, method=step["method"])
    opener = urllib.request.build_opener(NoRedirect())
    try:
        response = opener.open(request, timeout=step["timeout_seconds"])
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        raw = response.read(manifest["max_response_bytes"] + 1)
        if len(raw) > manifest["max_response_bytes"]:
            raise AssertionError("response body exceeds configured limit")
        text = raw.decode("utf-8", errors="replace")
        try:
            parsed = json.loads(text)
            json_error = False
        except (ValueError, TypeError):
            parsed, json_error = None, True
        return {
            "status": response.status,
            "headers": {k.lower(): v for k, v in response.headers.items()},
            "text": text, "json": parsed, "json_error": json_error,
        }


with MANIFEST.open("r", encoding="utf-8") as stream:
    _manifest = json.load(stream)
if _manifest.get("format_version") != 1:
    raise RuntimeError("unsupported workload manifest format")


@pytest.fixture
def case(request):
    """Expose the parametrized manifest case to setup-phase fixtures."""
    return request.param


@pytest.fixture
def http_response(case):
    """Perform HTTP I/O during setup so transport errors become JUnit <error>.

    Assertions remain in the test-call phase and therefore continue to produce
    JUnit <failure>. This preserves the semantic distinction consumed by the
    platform's deterministic JUnit reconciliation.
    """
    return _request(case["steps"][0], _manifest)


@pytest.mark.parametrize(
    "case", _manifest["cases"], indirect=True,
    ids=lambda case: case["test_id"],
)
def test_http_case(case, http_response):
    for assertion in case["assertions"]:
        actual = _actual(http_response, assertion["target"])
        _assert(actual, assertion["operator"], assertion["expected"], assertion["message"])
