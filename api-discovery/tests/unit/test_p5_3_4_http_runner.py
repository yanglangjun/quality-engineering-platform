"""Regression coverage for HTTP transport-error versus assertion-failure JUnit semantics."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
import xml.etree.ElementTree as ET

from api_discovery.verification.junit import JUnitParser


class _HealthyHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"code":200}')

    def log_message(self, format, *args):
        pass


def test_http_runner_emits_error_for_transport_and_failure_for_assertion(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HealthyHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        run_id = "runner-error-semantics"
        manifest = {
            "format_version": 1,
            "run_id": run_id,
            "project_id": "runner-test",
            "revision": "local",
            "base_url": f"http://127.0.0.1:{server.server_port}",
            "allowed_hosts": ["127.0.0.1"],
            "max_request_bytes": 1048576,
            "max_response_bytes": 1048576,
            "allow_redirects": False,
            "cases": [
                {
                    "case_id": "transport-error",
                    "test_id": f"{run_id}::transport-error",
                    "name": "unavailable HTTP endpoint",
                    "steps": [{
                        "step_id": "transport-request",
                        "method": "GET",
                        "url": "http://127.0.0.1:1/unavailable",
                        "headers": {},
                        "json": None,
                        "timeout_seconds": 2,
                    }],
                    "assertions": [{
                        "assertion_id": "transport-status",
                        "target": "status_code",
                        "operator": "equals",
                        "expected": 200,
                        "message": "transport endpoint should respond",
                    }],
                },
                {
                    "case_id": "assertion-failure",
                    "test_id": f"{run_id}::assertion-failure",
                    "name": "healthy endpoint with wrong expectation",
                    "steps": [{
                        "step_id": "assertion-request",
                        "method": "GET",
                        "url": f"http://127.0.0.1:{server.server_port}/health",
                        "headers": {},
                        "json": None,
                        "timeout_seconds": 2,
                    }],
                    "assertions": [{
                        "assertion_id": "assertion-status",
                        "target": "status_code",
                        "operator": "equals",
                        "expected": 418,
                        "message": "deliberately incorrect expected status",
                    }],
                },
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        junit_path = tmp_path / "junit.xml"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        runner_path = (
            Path(__file__).resolve().parents[2]
            / "src/api_discovery/verification/http_runner.py"
        )
        environment = os.environ.copy()
        environment["QE_MANIFEST_PATH"] = str(manifest_path)
        completed = subprocess.run(
            [
                sys.executable, "-m", "pytest", str(runner_path), "-q",
                f"--junitxml={junit_path}",
            ],
            capture_output=True,
            text=True,
            env=environment,
            timeout=30,
            check=False,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert completed.returncode == 1, completed.stdout + completed.stderr
    root = ET.parse(junit_path).getroot()
    # pytest wraps its suite in a <testsuites> root; counters live on
    # the nested <testsuite> element.
    suite = root.find(".//testsuite")
    assert suite is not None, ET.tostring(root, encoding="unicode")
    assert suite.attrib["tests"] == "2"
    assert suite.attrib["errors"] == "1"
    assert suite.attrib["failures"] == "1"
    parsed = JUnitParser().parse(
        junit_path.read_bytes(),
        run_id=run_id,
        case_ids=("transport-error", "assertion-failure"),
    )
    outcomes = {case.case_id: case.outcome for case in parsed.cases}
    assert outcomes == {
        "transport-error": "error",
        "assertion-failure": "failed",
    }
