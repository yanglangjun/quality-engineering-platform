# System Under Test Baseline

## Selected baseline

| Item | Decision |
|---|---|
| Project | RuoYi-Vue |
| Official repository | https://gitee.com/y_project/RuoYi-Vue |
| Branch | `springboot3` |
| Framework | Spring Boot 3.x (verify from checked-out POM) |
| Java baseline | JDK 17 container environment (verify project requirements) |
| Test scope | API automation |

## Immutable baseline record
Populate from the actual checkout. Do not guess versions or commit identifiers.

- Verified date: TBD
- Git remote URL: TBD
- Branch: `springboot3`
- Commit SHA: TBD
- Spring Boot version: TBD
- Java compiler/source target: TBD
- Maven version: TBD
- Database version and initialization scripts: TBD
- Redis version/configuration: TBD
- Runtime image tags and configuration: TBD

## Automated bootstrap

Run `./scripts/bootstrap-ruoyi.sh` from the repository root to clone the official `springboot3` branch into `.workspace/ruoyi-vue`. The script records the exact commit SHA in `.workspace/ruoyi-baseline.txt`. This downloaded upstream source is local workspace content and must not be committed into this repository.

## Environment principles
1. Run a local instance; do not execute write tests against a public demo.
2. Use a dedicated test database and test accounts.
3. Keep RuoYi business source unchanged.
4. Maintain test code and test data separately.
5. Pin the verified commit so upstream changes cannot silently alter test behavior.
6. Prefer a containerized JDK 17 environment for reproducibility.

## Verification checklist
- [ ] Clone the official `springboot3` branch.
- [ ] Record `git rev-parse HEAD`.
- [ ] Inspect root and module POM files.
- [ ] Verify Spring Boot and Java versions.
- [ ] Inspect database SQL and Redis requirements.
- [ ] Start the application with reproducible dependencies.
- [ ] Verify login and selected API endpoints.
- [ ] Record exact image tags and configuration.

A baseline update must record the old/new commit, dependency/runtime differences, affected tests, and verification results.