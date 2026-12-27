# Project Charter

## Vision
Develop practical test-development capability by independently designing, implementing, testing, and publishing a reproducible quality-engineering project. This is an engineering portfolio and learning project, not a commercial product or enterprise compliance platform.

## Mission
Connect the workflow: system under test → test requirements and acceptance criteria → test scenarios and cases → automated execution → isolated runner → result analysis → report → quality gate → CI.

## Initial scope
- System under test: RuoYi-Vue official Spring Boot 3.x branch.
- API automation first; initial business scope: authentication, user management, and role/permission behavior.
- Test suite independent from RuoYi business source.
- Docker-isolated execution, structured reports, deterministic quality gate, and at least one CI workflow.

## Capabilities to demonstrate
Test analysis and acceptance criteria; equivalence partitioning; boundary-value analysis; decision tables; state-transition testing; API automation; authentication and authorization testing; test-data setup/isolation/cleanup; Docker execution; timeout/logging/failure handling; result parsing/reporting; quality gates; CI/CD; and testing this platform itself.

## Constraints
- Individual development; target first usable release in approximately 4–6 weeks.
- Prioritize a complete, real, reproducible core workflow.
- Keep architecture simple and explainable; prefer mature tools.
- Use Docker Compose for local demonstration.
- Never claim a feature is implemented when it is only mocked or documented.

## Out of scope for the first release
Multi-tenant enterprise architecture, complex role/approval matrices, full requirements reverse-analysis engines, distributed runner pools, model-provider billing, cryptographic evidence chains, enterprise disaster recovery, bank/state-owned-enterprise compliance delivery, and UI automation.

Basic runner safety remains in scope: execution time/resource limits, non-privileged containers, and restricted access to host files and secrets.

## Feature decision checklist
1. Which test-development capability does it demonstrate?
2. Is it necessary for the core workflow?
3. Can one person implement and verify it within the schedule?
4. Is there a simpler established solution?
5. Will it displace time from test design, execution, data, reporting, or CI?
6. How will it be verified with real evidence?

## Definition of success
The developer can independently run, explain, debug, maintain, and demonstrate the project. It proves test design, independent automation, isolated execution, test-data handling, result analysis, quality gates, and CI integration.

## Change control
Any material scope expansion must explain its value, cost, schedule impact, and simpler alternatives. Do not expand into an enterprise product by default.