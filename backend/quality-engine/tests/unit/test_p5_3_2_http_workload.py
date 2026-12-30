from datetime import datetime, timezone

import pytest

from api_discovery.test_assets import TestAssertion, TestCase, TestStep
from api_discovery.verification import HttpWorkloadBuilder, HttpWorkloadPolicy, render_manifest


NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def _case(*, case_id="case-read", status="approved", steps=None, assertions=None,
          revision_refs=(), project_id="ruoyi", test_data=None):
    return TestCase(
        case_id=case_id, project_id=project_id, scenario_id="scenario-read",
        name="Read user", objective="Read an existing user",
        steps=steps or (TestStep("step-1", "http_request", "GET user",
            {"method": "GET", "path": "/system/user/{id}",
             "headers": {"Accept": "application/json"}}, 0),),
        assertions=assertions or (TestAssertion("assert-status", "status_code", "equals", 200),
            TestAssertion("assert-code", "$.code", "equals", 200)),
        revision_refs=revision_refs, status=status, test_data=test_data or {"path_params": {"id": 7}},
        created_at=NOW, updated_at=NOW,
    )


def _policy(**overrides):
    values = dict(base_url="http://127.0.0.1:8080/api",
        allowed_hosts=("127.0.0.1",), request_timeout_seconds=5,
        max_request_bytes=1024, max_response_bytes=2048)
    values.update(overrides)
    return HttpWorkloadPolicy(**values)


def test_builder_compiles_approved_case_to_data_only_manifest():
    manifest = HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi",
        revision="abc123", cases=(_case(),), policy=_policy())
    case = manifest["cases"][0]
    assert case["test_id"] == "run-1::case-read"
    assert case["steps"][0]["method"] == "GET"
    assert case["steps"][0]["url"] == "http://127.0.0.1:8080/api/system/user/7"
    assert case["assertions"][1]["target"] == "json:$.code"
    assert "source" not in manifest


def test_manifest_serialization_is_deterministic_and_json_only():
    builder = HttpWorkloadBuilder()
    manifest = builder.build(run_id="run-1", project_id="ruoyi", revision="r1",
        cases=(_case(),), policy=_policy())
    assert render_manifest(manifest) == render_manifest(manifest)
    assert render_manifest(manifest).endswith("\n")


@pytest.mark.parametrize("status", ["draft", "in_review", "retired"])
def test_builder_rejects_non_approved_case(status):
    with pytest.raises(ValueError, match="not approved"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(_case(status=status),), policy=_policy())


def test_builder_rejects_cross_project_and_revision_mismatch():
    with pytest.raises(ValueError, match="different project"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="other", revision="r1",
            cases=(_case(),), policy=_policy())
    with pytest.raises(ValueError, match="not approved for revision"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r2",
            cases=(_case(revision_refs=("r1",)),), policy=_policy())


@pytest.mark.parametrize("kind", ["setup", "teardown", "assertion", "custom"])
def test_builder_rejects_unsupported_step_kinds(kind):
    case = _case(steps=(TestStep("step-x", kind, "unsupported", {}, 0),))
    with pytest.raises(ValueError, match="unsupported step kind"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


@pytest.mark.parametrize("method", ["TRACE", "CONNECT", "OPTIONS", "DELETE /x", ""])
def test_builder_rejects_unsupported_methods(method):
    case = _case(steps=(TestStep("step-1", "http_request", "bad",
        {"method": method, "path": "/x"}, 0),))
    with pytest.raises(ValueError, match="unsupported HTTP method"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


@pytest.mark.parametrize("url", [
    "https://evil.example/x", "//evil.example/x", "file:///etc/passwd",
    "http://user:pass@127.0.0.1/x", "/x#fragment", "/x\\r\\nHost:evil",
])
def test_builder_rejects_unsafe_urls(url):
    case = _case(steps=(TestStep("step-1", "http_request", "bad",
        {"method": "GET", "url": url}, 0),))
    with pytest.raises(ValueError):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


def test_builder_rejects_missing_path_params_and_unresolved_template():
    case = _case(test_data={"path_params": {}})
    with pytest.raises(ValueError, match="missing path parameters"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


def test_builder_rejects_invalid_or_oversized_request_body():
    case = _case(steps=(TestStep("step-1", "http_request", "large",
        {"method": "POST", "path": "/x", "json": {"payload": "x" * 2000}}, 0),))
    with pytest.raises(ValueError, match="exceeds configured limit"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy(max_request_bytes=100))


def test_builder_rejects_invalid_timeout():
    case = _case(steps=(TestStep("step-1", "http_request", "slow",
        {"method": "GET", "path": "/x", "timeout_seconds": 6}, 0),))
    with pytest.raises(ValueError, match="timeout"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy(request_timeout_seconds=5))


def test_secret_references_are_preserved_as_names_not_values():
    case = _case(steps=(TestStep("step-1", "http_request", "auth",
        {"method": "GET", "path": "/x",
         "headers": {"Authorization": {"secret_env": "QE_API_TOKEN"}}}, 0),))
    manifest = HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
        cases=(case,), policy=_policy())
    assert manifest["cases"][0]["steps"][0]["headers"]["Authorization"] == {
        "secret_env": "QE_API_TOKEN"}
    assert "secret-value" not in render_manifest(manifest)


def test_builder_rejects_header_injection_and_reserved_headers():
    for headers in ({"X-Test": "safe\r\nInjected: yes"}, {"Host": "evil.example"}):
        case = _case(steps=(TestStep("step-1", "http_request", "bad",
            {"method": "GET", "path": "/x", "headers": headers}, 0),))
        with pytest.raises(ValueError):
            HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
                cases=(case,), policy=_policy())


@pytest.mark.parametrize("target", ["$.bad space", "$.foo-bar", "$.a..b", "$.$", "$.items[-1]"])
def test_builder_rejects_json_paths_outside_runner_subset(target):
    case = _case(assertions=(TestAssertion("a1", target, "equals", 1),))
    with pytest.raises(ValueError, match="unsupported assertion target"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


def test_builder_accepts_bare_root_json_path():
    case = _case(assertions=(TestAssertion("root", "$", "exists", None),))
    manifest = HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
        cases=(case,), policy=_policy())
    assert manifest["cases"][0]["assertions"][0]["target"] == "json:$"


def test_builder_accepts_request_body_above_64k_when_policy_allows_it():
    body = {"payload": "x" * 100_000}
    case = _case(steps=(TestStep("step-1", "http_request", "large",
        {"method": "POST", "path": "/x", "json": body}, 0),))
    manifest = HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
        cases=(case,), policy=_policy(max_request_bytes=200_000))
    assert len(render_manifest(manifest).encode("utf-8")) > 65_536


def test_builder_rejects_port_zero():
    case = _case(steps=(TestStep("step-1", "http_request", "bad",
        {"method": "GET", "url": "http://127.0.0.1:0/x"}, 0),))
    with pytest.raises(ValueError, match="port"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


def test_builder_rejects_unsupported_assertion_target_and_operator():
    bad_target = _case(assertions=(TestAssertion("a1", "__import__('os')", "equals", 1),))
    with pytest.raises(ValueError, match="unsupported assertion target"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(bad_target,), policy=_policy())
    bad_operator = _case(assertions=(TestAssertion("a1", "status_code", "matches", ".*"),))
    with pytest.raises(ValueError, match="unsupported assertion operator"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(bad_operator,), policy=_policy())


def test_builder_rejects_assertion_nan_and_non_json_values():
    case = _case(assertions=(TestAssertion("a1", "status_code", "equals", float("nan")),))
    with pytest.raises(ValueError, match="finite JSON"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


def test_builder_rejects_multiple_requests_in_single_case_for_this_increment():
    case = _case(steps=(
        TestStep("step-1", "http_request", "one", {"method": "GET", "path": "/a"}, 0),
        TestStep("step-2", "http_request", "two", {"method": "GET", "path": "/b"}, 1),
    ))
    with pytest.raises(ValueError, match="exactly one"):
        HttpWorkloadBuilder().build(run_id="run-1", project_id="ruoyi", revision="r1",
            cases=(case,), policy=_policy())


def test_policy_requires_base_host_allowlisted():
    with pytest.raises(ValueError, match="included in allowed_hosts"):
        _policy(allowed_hosts=("evil.example",))


def test_runner_is_fixed_source_and_does_not_interpolate_manifest_values():
    from pathlib import Path
    source = Path(__file__).parents[2] / "src/api_discovery/verification/http_runner.py"
    text = source.read_text(encoding="utf-8")
    assert "eval(" not in text
    assert "exec(" not in text
    assert "NoRedirect" in text
    assert "QE_MANIFEST_PATH" in text
