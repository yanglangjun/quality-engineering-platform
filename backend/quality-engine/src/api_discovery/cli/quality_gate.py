"""CLI adapter for provider-neutral quality-gate status."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence, TextIO

from api_discovery.verification import (
    JsonVerificationRepository,
    QualityGatePolicy,
    QualityGateStatusService,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qe-quality-gate-status",
        description="Emit a persisted quality-gate decision as CI-friendly JSON.",
    )
    parser.add_argument("--run-id", required=True, help="Persisted verification run ID")
    parser.add_argument(
        "--repository",
        default=".workspace/verification",
        help="Verification repository root (default: .workspace/verification)",
    )
    parser.add_argument("--policy-id", default="default")
    parser.add_argument("--policy-version", default="1")
    parser.add_argument("--minimum-pass-rate", type=float, default=1.0)
    parser.add_argument("--max-failed-cases", type=int, default=0)
    parser.add_argument("--max-error-cases", type=int, default=0)
    parser.add_argument("--max-skipped-cases", type=int, default=0)
    parser.add_argument("--pretty", action="store_true", help="Pretty-print the JSON payload")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Print the existing CI status payload and return its quality-gate exit code.

    Exit codes 0/1/2 are the quality decision contract; 3 indicates that the
    requested persisted evidence or policy could not be read or validated.
    """
    output = stdout if stdout is not None else sys.stdout
    errors = stderr if stderr is not None else sys.stderr
    args = build_parser().parse_args(argv)
    try:
        policy = QualityGatePolicy(
            policy_id=args.policy_id,
            version=args.policy_version,
            minimum_pass_rate=args.minimum_pass_rate,
            max_failed_cases=args.max_failed_cases,
            max_error_cases=args.max_error_cases,
            max_skipped_cases=args.max_skipped_cases,
        )
        repository = JsonVerificationRepository(args.repository)
        status = QualityGateStatusService(repository).status(args.run_id, policy=policy)
    except (OSError, TypeError, ValueError) as exc:
        print(f"qe-quality-gate-status: {exc}", file=errors)
        return 3

    payload = json.dumps(
        status.as_payload(),
        sort_keys=True,
        indent=2 if args.pretty else None,
        separators=None if args.pretty else (",", ":"),
    )
    output.write(payload + "\n")
    return status.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
