# Local Docker Environment

This environment runs the pinned RuoYi SB3 system under test and its required MySQL and Redis dependencies. The RuoYi source is checked out locally and is not committed to this repository.

## Prerequisites

- Docker Engine and Docker Compose plugin
- A local .env file based on .env.example
- The pinned RuoYi fixture at .workspace/ruoyi

Bootstrap the fixture if it is not already present:

~~~bash
bash scripts/integrations/ruoyi/bootstrap.sh
~~~

The bootstrap fetches the immutable commit recorded in [System Under Test Baseline](TARGET_BASELINE.md), checks out that exact commit detached, and writes .workspace/ruoyi-baseline.txt. Startup refuses to build from a different commit or remote.

No local Java, Maven, MySQL, or Redis installation is required. The RuoYi image uses a multi-stage build: Maven + JDK 17 compile the application, and a JRE 17 image runs the resulting JAR.

## Start MySQL and Redis

From the repository root:

~~~bash
cp .env.example .env
# Edit .env and set a local MYSQL_ROOT_PASSWORD.
bash scripts/dev/start-infra.sh
~~~

The startup script stages SQL files from .workspace/ruoyi/sql into .workspace/docker/mysql/init in this order:

1. The single ry_*.sql main schema file.
2. quartz.sql.

The upstream SQL files are copied, not modified. The script stops if it cannot identify exactly one main SQL file or cannot find quartz.sql.

## Build and start RuoYi

After MySQL and Redis report healthy:

~~~bash
bash scripts/integrations/ruoyi/start.sh
~~~

The startup script verifies the fixture's repository and commit against the pinned baseline before invoking Compose. Compose builds from the repository-root context using infrastructure/docker/Dockerfile.ruoyi; the Dockerfile copies the external checkout from .workspace/ruoyi.

The build runs:

~~~bash
mvn -B -ntp -pl ruoyi-admin -am clean package -DskipTests
~~~

The runtime container uses JRE 17 and runs as a non-root user. The upstream RuoYi business source is not modified. Compose injects the container-specific MySQL and Redis addresses through Spring Boot environment-variable overrides:

- MySQL: mysql:3306
- Redis: redis:6379

The JDBC URL uses the database name from MYSQL_DATABASE. The database root password is read from MYSQL_ROOT_PASSWORD; do not commit .env.

## Compose commands

The Compose file lives at infrastructure/compose/docker-compose.yml. Use the repository wrapper so project paths and the root .env file resolve consistently:

~~~bash
bash scripts/dev/compose.sh ps
bash scripts/dev/compose.sh logs -f ruoyi
bash scripts/dev/compose.sh logs -f mysql
bash scripts/dev/compose.sh logs -f redis
bash scripts/dev/compose.sh down
~~~

The wrapper sets the repository root as the Compose project directory. This is important because the build context and MySQL initialization bind mount intentionally reference repository-root paths.

The application listens on container port 8080 and is published on http://localhost:${RUOYI_HOST_PORT:-8080} by default. A running container alone does not prove the API is ready; inspect the application logs and then verify an actual API endpoint before treating deployment as complete.

## Ports and container networking

| Service | Host address | Address from another Compose service |
|---|---|---|
| MySQL | 127.0.0.1:3307 | mysql:3306 |
| Redis | 127.0.0.1:6380 | redis:6379 |
| RuoYi | http://127.0.0.1:8080 | ruoyi:8080 |

Host ports can be changed in .env. Containers must use Compose service names, not localhost, to reach one another.

## Persistence and initialization

MySQL and Redis use named Docker volumes. MySQL's /docker-entrypoint-initdb.d scripts run only when its data directory is initialized for the first time. Changing staged SQL files does not re-run initialization against an existing volume.

For a deliberate clean reset of this local test environment only:

~~~bash
bash scripts/dev/compose.sh down -v
bash scripts/dev/start-infra.sh
bash scripts/integrations/ruoyi/start.sh
~~~

**Warning:** down -v permanently deletes the local MySQL and Redis volume data.

This is a local development/test environment. Do not expose these ports to an untrusted network or reuse these credentials in production.
