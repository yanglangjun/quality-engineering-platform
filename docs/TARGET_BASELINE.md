# System Under Test Baseline

## Selected baseline

| Item | Decision |
|---|---|
| Project | RuoYi-Vue |
| Official repository | https://gitee.com/y_project/RuoYi-Vue.git |
| Branch provenance | springboot3 |
| Pinned commit | 72973e0687b1aa371c942cc7d7727c2f4d5635ce |
| Local checkout | .workspace/ruoyi |
| Framework | Spring Boot 3.x (verify from the pinned POM) |
| Java baseline | JDK 17 container environment (verify project requirements) |
| Test scope | API automation |

The repository URL, branch, and commit above are taken from the local ruoyi-baseline.txt metadata supplied for the existing checkout. The commit is now the explicit bootstrap/build pin; framework and toolchain details remain subject to inspection of that exact checkout.

## Immutable baseline record

- Baseline metadata recorded: 2026-12-27T16:18:38Z
- Git remote URL: https://gitee.com/y_project/RuoYi-Vue.git
- Branch provenance: springboot3
- Commit SHA: 72973e0687b1aa371c942cc7d7727c2f4d5635ce
- Checkout path: .workspace/ruoyi
- Spring Boot version: verify from pinned POM
- Java compiler/source target: verify from pinned POM
- Maven version: verify from pinned POM / container build
- Database version and initialization scripts: MySQL 8.4; source SQL from pinned checkout
- Redis version/configuration: Redis 7.4 Alpine; append-only enabled
- Runtime image tags and configuration: Maven 3.9.9 + Eclipse Temurin 17 builder; Eclipse Temurin 17 JRE runtime

## Automated bootstrap

Run:

~~~bash
bash scripts/integrations/ruoyi/bootstrap.sh
~~~

The script fetches the exact pinned commit and checks it out detached into .workspace/ruoyi; it does not follow the moving springboot3 branch head. It records the source URL, branch provenance, exact commit, checkout time, and path in .workspace/ruoyi-baseline.txt.

To update the fixture, review the upstream change first, then update the pinned commit in both the bootstrap script and this document. Run the RuoYi integration acceptance against the new exact SHA before treating the baseline as updated.

The downloaded upstream source is local workspace content and must not be committed into this repository.

## Environment principles

1. Run a local instance; do not execute write tests against a public demo.
2. Use a dedicated test database and test accounts.
3. Keep RuoYi business source unchanged.
4. Maintain test code and test data separately.
5. Pin the verified commit so upstream changes cannot silently alter test behavior.
6. Prefer a containerized JDK 17 environment for reproducibility.

## Verification checklist

- [ ] Fetch the pinned commit from the official repository.
- [ ] Confirm git rev-parse HEAD equals the pinned SHA.
- [ ] Inspect root and module POM files.
- [ ] Verify Spring Boot and Java versions.
- [ ] Inspect database SQL and Redis requirements.
- [ ] Start the application with reproducible dependencies.
- [ ] Verify login and selected API endpoints.
- [ ] Record exact image tags and configuration.

A baseline update must record the old/new commit, dependency/runtime differences, affected tests, and verification results.
