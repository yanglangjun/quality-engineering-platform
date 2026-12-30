# Repository Collaboration Workflow

The active collaboration contract is [Automated Repository Collaboration Workflow](docs/REPOSITORY_AUTOMATION_WORKFLOW.md). Read it before starting work. It supersedes historical instructions in this file or older handoff notes that require Claude Code to commit or push verification reports.

## Current operating model

- ChatGPT develops and commits maintained project assets directly to the public repository's `main`.
- Each implementation commit is followed by an acceptance task bound to its exact full 40-character SHA.
- ChatGPT publishes the Claude verification task to the private collaboration repository `yanglangjun/-qe-collaboration`.
- qe-monitor watches that private repository, retrieves the task, and starts an independent Claude verification thread.
- Claude verifies only; it writes the complete report to the local path specified by the qe-monitor integration contract.
- qe-monitor collects the local report and publishes it back to the private collaboration repository.
- The repository owner explicitly triggers ChatGPT to retrieve and review the report. ChatGPT does not automatically inspect reports or start the next development round.

## Role boundaries

- **ChatGPT:** product/technical planning, implementation, documentation, public-repository commits, acceptance-task preparation/publication, and owner-triggered report review.
- **qe-monitor:** task detection, task retrieval, Claude dispatch, local report collection, and private-repository report return.
- **Claude Code:** independent exact-SHA verification and local report-file creation only. No maintained-asset edits, fixes, Git staging, commits, pushes, or direct report publication.
- **Repository owner:** scope decisions, report-review trigger, and final acceptance/continuation authorization.

## Branch and evidence rules

- `main` is the only public development branch; no PR or feature-branch handoff unless the owner changes this rule.
- GitHub Actions owns deterministic tests. Claude focuses on uncovered complex, non-deterministic, real-environment, or independent acceptance checks.
- Every task and report must preserve the task identity and exact target SHA. A green CI run for another SHA is not evidence.
- PASS, FAIL, BLOCKED, and SKIPPED are distinct. Claude reports evidence; it does not approve a stage.
- The private collaboration repository defines the concrete task schema, intake convention, report destination, and return protocol. Inspect its current contract rather than guessing paths or filenames.
- Only one actor may publish to the private collaboration repository at a time. On conflicts or ambiguous task/report state, stop and reconcile; never overwrite evidence.

## Startup reading

For each new ChatGPT conversation, read `AGENTS.md`, `PROJECT_CONTEXT.md`, this file, `CLAUDE.md`, and `ACCEPTANCE.md`, then inspect the active-stage specification and current public `main` SHA. Before publishing an acceptance task, inspect the private collaboration repository and qe-monitor integration contract.
