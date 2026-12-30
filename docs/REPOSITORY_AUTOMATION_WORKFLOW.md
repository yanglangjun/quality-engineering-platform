# Automated Repository Collaboration Workflow

**Status:** Active repository-wide collaboration contract  
**Last updated:** 2026-12-30  
**Default branch:** `main`

This document supersedes any older instructions that require Claude Code to commit or push verification reports. It is the durable source of truth for the handoff between ChatGPT, the private collaboration repository, qe-monitor, local Claude Code, and the repository owner.

## 1. Participants and responsibilities

| Participant | Responsibility | Must not do |
|---|---|---|
| ChatGPT (repository maintainer) | Plan work; inspect project contracts; implement code/docs; commit changes directly to this public repository's `main`; prepare an exact-SHA Claude acceptance task; publish that task to the private collaboration repository; review a report only when the owner explicitly asks. | Treat an unreviewed report as approval; automatically begin the next stage. |
| Private collaboration repository (`yanglangjun/-qe-collaboration`) | Transport Claude task instructions and returned reports between ChatGPT and qe-monitor. | Become the source of truth for public project code or acceptance criteria. |
| qe-monitor | Monitor the private collaboration repository; detect and retrieve a new task; initiate an isolated Claude verification thread; collect its local report file; publish the report back to the private collaboration repository. | Modify public project code, approve a stage, or trigger the next development round automatically. |
| Claude Code | Independently verify the exact target commit; run the checks required by the task; write a factual report to a local file for qe-monitor to collect. | Modify maintained project assets; fix defects; stage, commit, or push code or reports; approve continuation. |
| Repository owner (user) | Make scope/acceptance decisions and explicitly trigger ChatGPT to inspect returned reports and decide the next step. | — |

## 2. Standard end-to-end sequence

1. **Plan and implement.** ChatGPT reads the current repository contracts and relevant specifications, implements one coherent increment, and commits it directly to public repository `main`.
2. **Bind acceptance to an immutable revision.** After the implementation commit exists, ChatGPT prepares a Claude task that names the exact full 40-character target commit SHA. The task also states the acceptance scope, relevant risks, and any checks not already covered by the standard `/verify-commit` workflow.
3. **Publish the task privately.** ChatGPT submits the task instructions to `yanglangjun/-qe-collaboration` using the task format and intake location defined by that repository's current qe-monitor integration contract. Do not invent or assume a path, filename, schema, or trigger convention; inspect the private repository/monitor contract before the first task or whenever that contract changes.
4. **Monitor and dispatch.** qe-monitor detects the new task, retrieves its instructions, and starts an independent Claude thread for that task. The task must preserve the target SHA and task identity end to end.
5. **Verify and write a local report.** Claude fetches the relevant public commit and performs independent verification. It writes the complete report to the local report-file location required by the qe-monitor integration contract. The report identifies the exact SHA and distinguishes PASS, FAIL, BLOCKED, and SKIPPED. Claude does not publish the report itself.
6. **Return the report.** qe-monitor collects the local report file and submits it to the private collaboration repository according to that repository's report-return contract. The report must retain the task identity and target SHA so it can be matched unambiguously.
7. **Human-triggered review.** The owner explicitly asks ChatGPT to inspect the returned report. ChatGPT then retrieves the report, checks its task identity and exact target SHA, evaluates evidence against the acceptance contract and exact-SHA CI, and explains the result.
8. **Decision and next round.** Only after reviewing the evidence does the owner decide whether to accept, request changes, or stop. ChatGPT must not infer authorization for the next stage from a Claude PASS or automatically start another implementation round.

## 3. Exact-SHA and evidence rules

- Every acceptance task must identify one immutable, full 40-character public commit SHA. A branch name such as `main` is not an acceptable substitute.
- Claude must verify the named SHA, not silently substitute a newer `main` head. If the target is unavailable or the task is inconsistent, report BLOCKED.
- GitHub Actions is the default executor for repeatable deterministic tests. Local Claude verification is reserved for complex, non-deterministic, real-environment, or independent acceptance checks not reliably covered by CI.
- For `/verify-commit <SHA>`, inspect GitHub Actions for that exact SHA. Do not rerun the full deterministic suite by default; add only the stage-specific or uncovered local checks.
- A green CI run for another SHA is not evidence for the target SHA. A report must state the actual CI run and conclusion, or explicitly say it could not be established.
- PASS, FAIL, BLOCKED, and SKIPPED are distinct. A skipped or blocked check is never a pass. Report only commands actually run and evidence actually observed.
- Claude reports findings; ChatGPT assesses them against the contract; the owner makes the acceptance decision.

## 4. Role and write boundaries

- ChatGPT is the only participant authorized to modify maintained project assets in this public repository and commit implementation/documentation changes to its `main`.
- Claude is verification-only. It may inspect, run checks, use disposable verification artifacts, and write its local report file. It must not modify maintained assets or perform Git write operations (`add`, `commit`, `push`, `merge`, `rebase`, `reset`, `clean`, or equivalent).
- qe-monitor may write task/report transport records only within the explicitly approved private collaboration repository contract. It does not write to the public project repository.
- The private collaboration repository is a transport channel, not an approval channel. Task publication authorizes the specified verification only; report publication does not approve the result.
- Do not expose credentials in task files, prompts, logs, or reports. Use the credential and access controls configured for each component.
- Do not start Claude automatically from ChatGPT or bypass the qe-monitor handoff. Dispatch belongs to qe-monitor.

## 5. Serial development and concurrency

- `main` is the only shared development branch. Do not create branches or PRs unless the owner changes this policy.
- Do not start the next serial engineering stage until the current stage's exact-SHA acceptance requirements are satisfied and the owner explicitly authorizes continuation where required by `ACCEPTANCE.md`.
- Only one actor should publish to the private collaboration repository at a time. ChatGPT task publication and qe-monitor report publication must not race. If the integration reports a conflict or ambiguous task/report state, stop and reconcile rather than overwrite.
- A task/report transport commit may trigger private-repository automation; it is not the public implementation commit and must not be confused with the CI run for the target SHA.

## 6. Contract ownership and change management

- `ACCEPTANCE.md` remains the source of truth for the current round's acceptance scope, target SHA, expected results, and stage-specific report requirements.
- This document defines the cross-tool collaboration process. `AGENTS.md` defines repository-wide contributor rules; `CLAUDE.md` defines Claude's verification-only instructions; `PROJECT_CONTEXT.md` is the durable project handoff summary.
- The private collaboration repository and qe-monitor own the concrete task intake, dispatch, local report path, and report-return protocol. Keep those details documented there and update this repository's reference when they change.
- When workflow contracts conflict, stop and reconcile the documents before dispatch. Do not follow stale instructions that ask Claude to commit or push a report.
- Preserve reports as immutable historical evidence. Do not overwrite prior reports; use the report identity/naming rules in the private collaboration contract.

## 7. New ChatGPT conversation startup

At the start of work in a new ChatGPT conversation:

1. Read `AGENTS.md`, `PROJECT_CONTEXT.md`, `WORKFLOW.md`, `CLAUDE.md`, and the current `ACCEPTANCE.md`.
2. Read the current implementation baseline and the specification for the active stage.
3. If preparing an acceptance task, inspect the private collaboration repository and qe-monitor contract for the current task schema and intake convention; do not rely on remembered paths or guess them.
4. Confirm the current public `main` SHA and bind all work/acceptance to exact commits.
5. Do not assume an earlier Claude report was reviewed or accepted unless the owner has explicitly triggered that review in the current workflow.
