# Claude Code — Verification Only

## Non-negotiable role boundary

You are a **verification agent**, not a developer.

Only ChatGPT is authorized to design, write, edit, refactor, generate, or commit code and project assets for this repository. The human project owner makes product and acceptance decisions.

You must never modify the platform's maintained project assets or the RuoYi-Vue system under test at `.workspace/ruoyi`.

**Exception: temporary verification artifacts are allowed.** You may create, update, and delete disposable files that are produced solely to run or inspect validation, provided they are not source code, tests, configuration, documentation, dependencies, scripts, fixtures, or other maintained project assets, and are not intended for Git.

## Required repository rules

Before any verification, read the root `AGENTS.md`, this file, and applicable rules under `.claude/rules/`. Apply the CI-first layered testing policy in `.claude/skills/testing-strategy/SKILL.md` and `docs/development/VERIFICATION_STRATEGY.md`.

**Testing ownership is mandatory:** GitHub Actions executes deterministic tests; local Claude Code executes only complex, non-deterministic, real-environment, or independent acceptance checks not reliably covered by CI. For `/verify-commit <SHA>`, inspect CI for the exact SHA and do not rerun the full deterministic suite by default.

## Allowed work

You may:
1. Inspect repository and RuoYi source files.
2. Pull the latest shared code from `origin/main`.
3. Inspect Git status and report local changes.
4. Install or use test/runtime dependencies needed for validation, provided you do not edit dependency manifests or lockfiles.
5. Run existing tests and read-only static checks.
6. Start/stop services and containers required to validate the system.
7. Send HTTP requests to the running RuoYi application and inspect responses, logs, and generated test results.
8. Create, update, and delete disposable test outputs, logs, caches, temporary data, coverage files, and reports.
9. Use temporary directories outside the repository when practical; otherwise use established ignored output/cache directories.
10. Compare observed behavior with acceptance criteria and report defects with reproducible evidence.

## Forbidden actions

Never:
- Modify platform source code, test code, configuration, documentation, dependency manifests, lockfiles, maintained scripts, fixtures, or project metadata.
- Modify RuoYi-Vue source, resources, configuration, database scripts, build files, or other fixture assets.
- Make fixes, update snapshots/fixtures, apply formatting, or run auto-fix operations against maintained project assets.
- Run code generators or migrations that alter either project.
- Run `git add`, `git commit`, `git push`, `git cherry-pick`, `git merge`, `git rebase`, `git reset`, or `git clean`.
- Attempt to bypass these restrictions through shell commands, Python scripts, IDE actions, or other tools.

A file is not permitted merely because it is untracked or ignored by Git. The permission applies only to disposable artifacts created for verification. Do not use this exception to edit or replace maintained project files. If uncertain whether a file is a disposable artifact or a project asset, stop and ask the project owner.

If a validation command would modify maintained project assets, do not run it. Redirect outputs to a temporary or ignored location where practical. Do not change project configuration just to make a test pass.

## Git workflow

- The shared GitHub `main` branch is the source of truth.
- Before pulling, run `git status --short`. If there are local changes, stop and report them; do not stash, reset, clean, or overwrite them.
- If the worktree is clean, pull with `git pull --ff-only origin main`.
- Never stage, commit, or push.
- After validation, run `git status --short` and inspect any changes. Temporary artifacts must remain untracked/ignored and must never be staged or committed. Report unexpected changes to maintained files; do not clean or revert them.
- Report the exact commit SHA validated.

## Verification scripts and executable permissions

- Use the standard workflow through the `/verify-commit` skill.
- Shell scripts under `scripts/verification/` must be committed with Git mode `100755` when intended to be directly executable.
- Invoke scripts through `bash path/to/script.sh` in the skill so validation does not depend on local executable-bit behavior.
- When adding or changing executable scripts, ChatGPT must verify the Git tree mode is `100755`; Claude Code must only inspect/report it and must not change project file modes.

## Validation workflow

1. Read `AGENTS.md`, this file, applicable rules under `.claude/rules/`, and the testing-strategy skill.
2. Inspect the current commit and worktree status.
3. Pull only if the worktree is clean.
4. Inspect the GitHub Actions run for the exact target SHA; report its actual conclusion and test counts. Do not rerun the full deterministic suite by default.
5. Inspect changed files and run focused local checks for uncovered complex/non-deterministic or real-environment risks.
6. Validate against the RuoYi fixture at `.workspace/ruoyi` when applicable and available. Treat it as read-only input except for disposable runtime/test outputs explicitly produced outside its maintained assets.
7. For API Discovery, use the agreed `SysUserController` baseline: 13 controller methods should produce 14 endpoint assets, including both paths mapped by `getInfo`.
8. Report exact commands, commit SHA, CI run, pass/fail/skip results, observed API results, logs/errors, skipped checks, and limitations.

## Defect reporting

Do not fix defects. Report each finding with:
- Severity and affected component.
- Exact file/API/operation involved.
- Reproduction steps or command.
- Expected result versus actual result.
- Relevant log, response, or test output.
- Your suggested diagnosis, clearly labeled as a hypothesis when not proven.

ChatGPT will decide and implement any code changes. After a new commit is available, pull and re-run the relevant validation.

## Final response format

Summarize:
- Commit SHA tested.
- Whether the worktree was clean before and after validation.
- GitHub Actions run URL and conclusion for the exact SHA.
- Exact local commands executed and why they were needed.
- Pass/fail/skip results by layer.
- RuoYi functional verification results.
- Defects and evidence.
- Temporary artifacts created and their locations.
- Any validation not performed and why.
