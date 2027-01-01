# ADR-002: Isolated Verification Execution

- Status: Accepted

## Decision

Verification runs execute against an isolated checkout pinned to the task's exact target Commit SHA. The base and target commits define the Diff and are verified before execution.

The execution environment is separate from QEP's stable application deployment and database. It uses a dedicated unprivileged service identity, least-privilege credentials, restricted network access, and a disposable task workspace.

## Responsibilities

- QEP creates the immutable task and owns business state.
- qe-monitor prepares the isolated checkout, validates commit and Diff identity, invokes the external executor, and returns evidence and reports.
- Claude Code may run local checks inside the restricted workspace but cannot modify tracked source files, Git metadata, QEP business data, or stable deployment resources.
- GitHub Actions remains responsible for deterministic CI checks.
- The user decides whether a report is accepted.

## Invariants

- Never substitute a branch head for the requested target SHA.
- Never execute tests against QEP's stable production database.
- Never expose source repository or provider credentials to untrusted repository commands.
- Never allow the execution engine to promote, deploy, or modify the stable application.
- Execution failure, verification failure, and human rejection remain distinct outcomes.
