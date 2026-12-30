# Manual Claude Test Task Trigger

Status: approved product direction; UI, API, and execution integration are not yet claimed as implemented.

## 1. Purpose

Provide a user-controlled entry point in the Quality Engineering Platform (QEP) to create and trigger a Claude-assisted test/acceptance task for an exact GitHub code version.

The QEP page is the task initiation surface. qe-monitor must not infer business intent from GitHub branch or commit changes.

## 2. Four required inputs

A Claude test task requires exactly these four essential business inputs:

| Display label | Contract field | Requirement |
|---|---|---|
| Repository address | `repository_url` | Required GitHub repository URL |
| Branch name | `branch` | Required branch associated with the target code |
| Code version (Commit SHA) | `target_commit_sha` | Required full commit SHA |
| Test prompt | `acceptance_prompt` | Required complete testing/acceptance instructions |

The branch records the intended development line. The full commit SHA is the immutable code identity and is authoritative for checkout and execution. A branch moving after task creation must not change the task's target code.

## 3. Task creation behavior

When the user clicks the test action:

1. Validate all four inputs.
2. Verify that the repository is a supported GitHub repository.
3. Verify that the branch exists in that repository.
4. Verify that the full commit SHA resolves in that repository.
5. Verify that the target commit is associated with the selected branch according to the agreed validation policy. Do not replace the requested SHA with the branch head.
6. Snapshot the exact test prompt content.
7. Create a task with a unique task ID and submit it to QE Collaboration.
8. Display the created task and its lifecycle state.

If validation or task registration fails, show an actionable error and do not claim that execution has started.

## 4. Prompt immutability and provenance

The test prompt is part of the task's immutable input. At minimum, the task record must preserve:

- Exact prompt content or a durable immutable reference to it.
- Prompt content digest (for example SHA-256).
- Prompt source path and source commit/release when the prompt originates from Git.
- Prompt schema/version if one is defined.

Execution must use the snapshotted prompt content. It must not silently load the latest version of a mutable prompt file.

## 5. Generated runtime metadata

The platform may add task ID, requester, creation timestamp, project ID, execution ID, permission profile, and result destination. These are platform/runtime metadata, not additional required business inputs.

Credentials, API keys, and private environment configuration must never be included in the four inputs or persisted in task payloads.

## 6. Results and status

QEP must distinguish:

- Task lifecycle state.
- Agent/runtime execution status.
- Test verdict: PASS, FAIL, BLOCKED, or INSUFFICIENT_EVIDENCE.
- Human acceptance decision.

An Agent can finish successfully while returning a FAIL verdict. The UI must show the report and evidence references supporting the verdict.

## 7. Scope boundaries

- QEP owns the user-facing test initiation and test-result experience.
- QE Collaboration owns cross-tool task registration, coordination, and shared task records.
- qe-monitor owns local task retrieval, checkout, runtime invocation, monitoring, cancellation, and result publication.
- Claude is the testing/acceptance executor, not the authority for task scope or final delivery acceptance.
- Deterministic CI remains a separate, preferred execution path for repeatable checks.

This document defines target behavior. It does not imply that the current QEP Web execution-launch route is already enabled or that the current frontend already implements this form.
