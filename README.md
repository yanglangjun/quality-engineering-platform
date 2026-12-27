# Quality Engineering Platform

An open-source engineering portfolio project for API test design, automated execution, isolated test running, reporting, and CI quality gates.

> This is a hands-on test-development project, not a commercial enterprise governance platform.

## Goal

Build a reproducible workflow connecting test analysis, API test cases, independent automation, test-data management, Docker-isolated execution, result analysis, reporting, quality gates, and CI.

## System under test

- Project: [RuoYi-Vue](https://gitee.com/y_project/RuoYi-Vue)
- Branch: `springboot3`
- Initial scope: API automation
- Priority areas: authentication, user management, and role/permission behavior
- Department management is a secondary scope if time permits.

RuoYi is the system under test. Its business source should remain unmodified. The test suite and test data are maintained independently. The exact upstream commit and dependency versions will be recorded after checkout; they will not be guessed.

## Bootstrap the system under test

After cloning this repository, run the bootstrap script from its root:

```bash
chmod +x scripts/bootstrap-ruoyi.sh
./scripts/bootstrap-ruoyi.sh
```

The script clones the official `springboot3` branch into `.workspace/ruoyi-vue`, prints the checked-out commit SHA, and writes a local baseline record. The downloaded RuoYi source is intentionally not committed into this repository.

Requirements: Git and network access to Gitee. Use `--help` to see the supported options. The script refuses to overwrite an existing destination.

## Start the local RuoYi dependencies

After running `./scripts/bootstrap-ruoyi.sh`, copy `.env.example` to `.env`, set a local MySQL root password, and run:

```bash
bash scripts/start-infra.sh
```

This starts MySQL and Redis in Docker and stages the checked-out RuoYi SQL files for MySQL's first initialization. Once both dependencies are healthy, build and start the RuoYi application container:

```bash
bash scripts/start-ruoyi.sh
```

See [Docker environment guide](docs/DOCKER_ENVIRONMENT.md) for build details, ports, persistence, and reset behavior.

## Planned technology direction

| Area | Initial choice |
|---|---|
| Backend | Python + FastAPI |
| Frontend | Vue 3 + TypeScript |
| Persistence | PostgreSQL |
| System under test | RuoYi-Vue, Spring Boot 3.x |
| API automation | Java, JUnit 5, REST Assured, Maven |
| Execution isolation | Docker |
| Local orchestration | Docker Compose |
| CI | GitHub Actions |

These are planned choices; implementation and exact versions will be recorded as they are verified.

## Repository layout

```text
.
├── docs/
│   ├── API_TEST_PLAN.md
│   ├── ROADMAP.md
│   └── TARGET_BASELINE.md
├── test-projects/
│   └── ruoyi-api-tests/
├── PROJECT_CHARTER.md
├── README.md
└── LICENSE
```

## Development principles

- Prefer working, explainable, testable software over unnecessary complexity.
- Keep the system under test and test code independent.
- Report only results from real executions; do not present mocked results as real.
- Start with API testing; UI automation is out of scope for the first phase.
- Add features only when they demonstrate relevant quality-engineering skills and fit the schedule.
- Keep the architecture simple enough for one person to understand and maintain.

## Status

- [x] Public repository created
- [x] Initial project scope defined
- [ ] Clone and pin the RuoYi SB3 commit
- [x] Reproduce MySQL and Redis dependencies in Docker
- [ ] Build and start the RuoYi application container
- [ ] Build the independent API test suite
- [ ] Implement Docker runner, reports, quality gates, and CI

## License

MIT. See [LICENSE](LICENSE).