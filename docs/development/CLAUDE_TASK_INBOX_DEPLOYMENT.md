# QEP 与 qe-monitor 外部测试执行器交接部署

> **现状说明（2027-01-01）：** 本文描述当前已实现的任务 Inbox、人工提示词快照和 qe-monitor 交接协议，仅作为现有实现与兼容性依据。当前产品目标是由 QEP 提供已确认的需求与验收标准、代码 Diff 两项业务输入，再交由外部 Claude Code 测试执行器分析和验证。QEP 本身不内置大模型客户端或 Agent Runtime。本文中的 `acceptance_prompt` 是当前协议字段，不代表目标产品仍要求用户逐次编写提示词。在新协议实现并完成兼容迁移前，不得擅自删除或破坏当前交接字段。

## Shared task inbox

QEP writes immutable task snapshots to `QE_COLLABORATION_TASK_INBOX`; qe-monitor must use the exact same absolute directory. An explicitly configured empty or relative path is rejected. If the variable is unset, QEP defaults to `collaboration-tasks/inbox` beside `QE_PROJECT_DATABASE`.

The task snapshot is JSON schema version 1 and contains exactly:

- `schema_version`, `task_id`, `created_at`
- `repository_url`, `branch`, `target_commit_sha`
- `acceptance_prompt`, `prompt_sha256`, `status=queued`

The SHA-256 digest is computed over the exact UTF-8 prompt bytes. The prompt limit is 50,000 characters; the HTTP JSON request limit is 350,000 bytes. QEP validates the credential-free GitHub HTTPS URL, branch ref syntax, full 40-character commit SHA, JSON content type and same-origin browser requests. qe-monitor remains responsible for fetching the repository, verifying that the exact commit is reachable from the supplied branch, and checking out that exact SHA. The branch is provenance; it is never used as a moving checkout target.

QEP writes a temporary file, flushes and fsyncs it, atomically renames it into the inbox, and fsyncs the directory. Temporary `.tmp` files are never tasks. Task input files are not modified by qe-monitor; it moves them through lifecycle directories.

## Lifecycle directories and event contract

qe-monitor moves the immutable task file through:

`inbox/` → `processing/` → `ready/` → `running/` → `completed/` or `failed/`

Preparation failures are moved to `blocked/`. The QEP reader also tolerates a `cancelled/` directory for forward compatibility.

Append-only events are written to `events/{task_id}.jsonl`. Every non-empty line is one JSON object with:

- `schema_version: 1`
- `event_id`: unique 32-character lowercase hexadecimal ID
- `task_id`: the immutable task ID
- `status`: `claimed`, `prepared`, `running`, `completed`, `failed`, `blocked`, or `cancelled`
- `occurred_at`: timezone-aware ISO-8601 timestamp
- `details`: JSON object containing transition-specific metadata

QEP validates every event line, identity, status, timestamp and details object. Malformed JSON, non-object JSON, unsupported versions, mismatched task IDs and invalid fields produce a controlled corruption response; they are not silently ignored.

## External execution report contract

The completed external test execution report is atomically published as `reports/{task_id}.json`. The current qe-monitor Claude Agent SDK producer includes:

- Task/repository provenance: `task_id`, `repository_url`, `branch`, `target_commit_sha`, `prompt_sha256`, `completed_at`
- Execution outcome: `execution_status`
- External test verdict: `test_verdict` (for example `PASS`, `PASS_WITH_WARNINGS`, `FAIL`, `BLOCKED`, `INCONCLUSIVE`, `INSUFFICIENT_EVIDENCE`)
- Report content: `summary`, `findings[]`, `evidence[]`, `raw_output`
- External executor metadata: `agent.model`, session/timing/turn/cost/tool metadata and terminal information
- Runtime errors, if any

The QEP reader accepts the producer's `test_verdict` field and the legacy `verdict` alias. It validates the report object, task identity, verdict, execution status, summary, findings, evidence and external executor metadata. The `agent` JSON property is part of the current external report schema; it does not indicate that QEP hosts an Agent runtime. A report is immutable after publication. Do not rewrite a report to make an external executor conclusion appear as a platform-owned P5 TestReport.

## Durable QEP records and user-facing separation

QEP persists each task as an `IndependentVerificationRecord` beneath `QE_VERIFICATION_RECORD_ROOT/independent-verifications/{task_id}.json`. The default record root is beside the project database under `verification-records`. It retains the immutable prompt snapshot/hash, project association when the repository URL matches exactly one registered project, branch, exact commit SHA, task events, report snapshot, external provider/model metadata and human decision history.

Task lifecycle, external test verdict and human acceptance decision are separate fields. Human decisions are append-only and require a note for rejection or acceptance-with-follow-up. The external executor cannot set the human decision.

These records are not TestScenario/TestCase assets and are not P5 VerificationRun/TestCaseResult/TestReport records. P5 remains the authoritative platform-executed test result model. The browser exposes separate Claude Independent Verification History and P5 Verification Results workbenches.

P5 artifact files are stored beneath `QE_VERIFICATION_ARTIFACT_ROOT`; by default this is `QE_VERIFICATION_ROOT/artifacts`. QEP artifact downloads are bounded and verify safe relative paths, regular-file type, exact size and SHA-256 before returning bytes.

## Least-privilege filesystem permissions

Use a dedicated Unix group (the current deployment uses `qe-collaboration`) rather than world-writable permissions. A typical directory layout is:

- `/var/lib/qe-shared`: `root:qe-collaboration`, mode `2710`
- `/var/lib/qe-shared/collaboration-tasks`: `root:qe-collaboration`, mode `2710`
- `/var/lib/qe-shared/collaboration-tasks/inbox`: `root:qe-collaboration`, mode `2770`

Both service accounts must be supplementary members of the shared group. Set `UMask=0007` for both QEP and qe-monitor. QEP requires create/write access to the inbox and read access to events/reports. qe-monitor requires read/claim/move access to task files and create/write access to lifecycle directories, events and reports. Keep private Claude credentials in the qe-monitor service environment/credential store, never in task files, reports, repository content or QEP configuration.

The current deployment has already passed bidirectional create/read/rename/delete checks under the `lenovo` and `qe-monitor` service identities. The permission details above document that working setup; do not loosen permissions to `0777`.

## Service configuration

QEP service environment:

```ini
QE_COLLABORATION_TASK_INBOX=/var/lib/qe-shared/collaboration-tasks/inbox
QE_VERIFICATION_RECORD_ROOT=/var/lib/qe-platform/verification-records
QE_VERIFICATION_ROOT=/var/lib/qe-platform/verification
# Optional override; default is QE_VERIFICATION_ROOT/artifacts
QE_VERIFICATION_ARTIFACT_ROOT=/var/lib/qe-platform/verification/artifacts
```

qe-monitor must set `QE_COLLABORATION_TASK_INBOX` to the same absolute inbox path. It runs the manual task consumer and writes its own state/workspaces beneath its private service-owned directories.

After changing systemd unit or drop-in configuration, run `systemctl daemon-reload` and restart the relevant service so the process receives the new environment. Never print credential files or paste secrets into diagnostic output.

## Operational verification

- Confirm QEP and qe-monitor resolve the same absolute inbox path.
- Confirm the service accounts are supplementary members of the shared group.
- Confirm the directory modes and umasks preserve group write while denying world access.
- Confirm QEP health returns HTTP 200 and the running QEP process has the expected inbox environment variable.
- Submit one harmless manual task and verify queued → claimed → prepared → running → completed/failed/blocked events, report publication, QEP status display and durable independent-verification history.
- Verify the exact commit SHA and prompt hash in both task snapshot and durable QEP record.
- Do not run provider smoke tests or real Claude Code tasks unless the qe-monitor credentials are configured and the user explicitly authorizes the external API call.
