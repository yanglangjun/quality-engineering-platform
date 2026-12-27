# Initial Delivery Roadmap

Target duration: approximately 4–6 weeks for one developer. Working, verified software takes priority over calendar milestones.

| Stage | Focus | Deliverable |
|---|---|---|
| 1 | Run the bootstrap script, verify RuoYi SB3 baseline, and reproduce dependencies | Downloaded target source, recorded commit, and repeatable environment |
| 2 | Analyze APIs, design cases, build Java automation | Test plan and first executable API tests |
| 3 | Implement test-data setup/cleanup and user tests | Repeatable independent API suite |
| 4 | Add authentication/permission tests and Docker runner | Isolated execution, logs, timeout, result collection |
| 5 | Connect platform, parse reports, implement quality gate | Real end-to-end execution workflow |
| 6 | Add CI, platform tests, docs, and demo | Reproducible public portfolio release |

## Priority order
1. Real test execution against the selected system.
2. Reliable test data and independent automation.
3. Runner isolation and failure handling.
4. Accurate reports and deterministic quality gates.
5. CI integration and platform self-testing.
6. Presentation and documentation.

## Scope guard
Do not add UI automation, multi-tenancy, distributed runner pools, complex approval workflows, billing, or enterprise compliance features to the first release without a concrete test-engineering need and an explicit schedule revision.