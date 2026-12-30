# Repository Collaboration Workflow

## Roles

- **ChatGPT (repository maintainer):** plans work, edits code and documentation, maintains `ACCEPTANCE.md`, and pushes contract/implementation commits directly to `main`.
- **Claude Code (independent executor):** fetches `main`, follows the current `ACCEPTANCE.md`, runs required checks, records raw evidence in `reports/acceptance-YYYY-MM-DDTHH-mm-ssZ.md`, and pushes the report to `main`.
- **Repository owner:** makes scope and acceptance decisions, and explicitly authorizes continuation or revert.

## Single-branch rule

- `main` is the only working branch for this collaboration.
- Do not create or switch branches and do not use PRs as a handoff mechanism unless the owner changes this policy.
- Never force-push, reset shared history, or rewrite published commits.

## Mandatory push order

1. **Contract first:** ChatGPT completes and pushes the round's `ACCEPTANCE.md` update to `main`. If there is implementation work, ChatGPT pushes that work before asking Claude to verify it.
2. **Pull and verify:** Claude waits for the ChatGPT push to finish, fetches/pulls the latest `origin/main` with fast-forward only, reads the exact contract from that commit, and verifies the specified target SHA.
3. **Report second:** Claude writes the report under `reports/`, commits it, and pushes to `main` only after the review is complete. Claude does not amend, reset or force-push.
4. **CI:** GitHub Actions runs on the resulting push. Wait for the run to complete and capture its exact head SHA and conclusion.
5. **Review and decision:** ChatGPT reads the report and CI evidence, compares them with the contract, and prepares the next contract/update. The owner decides whether to continue or revert.

## No concurrent pushes

- Only one actor may push at a time.
- Claude must not begin a report push while ChatGPT is pushing; ChatGPT must not push a new contract or implementation while Claude is pushing its report.
- Before pushing, each actor fetches `origin/main` and confirms the local expected parent is still the remote head. If main advanced unexpectedly, stop, fetch, inspect, and reconcile; never force-push.
- A contract/report push may itself trigger CI. Do not confuse the CI run for a report commit with the CI run for the implementation/target SHA under review.

## Evidence and acceptance

- `ACCEPTANCE.md` is the source of truth for the current round's scope, target SHA, commands, expected results and report requirements.
- Each report is immutable historical evidence. Do not overwrite or delete prior reports; use the UTC timestamp-based filename (seconds precision) and a documented rerun suffix when necessary.
- Record exact commands, raw stdout/stderr and exit codes. Never invent or silently summarize raw evidence.
- CI evidence is tied to an exact commit SHA. A successful run for a different SHA is not proof for the target.
- Claude's PASS/FAIL/BLOCKED is an independent assessment, not owner authorization.
- Do not start the next serial engineering stage until the owner has explicitly approved it.

## Conflict and recovery

If a push is rejected or `main` changes during work, stop. Fetch the new head, inspect the intervening commits and working tree, then continue only with a fast-forward-compatible update. Do not force-push or discard another actor's work.
