# Local Docker Environment

This environment runs the RuoYi SB3 system under test and its required MySQL and Redis dependencies. The RuoYi source is checked out locally and is not committed to this repository.

## Prerequisites

- Docker Engine
- Docker Compose plugin
- RuoYi source downloaded by `bash scripts/bootstrap-ruoyi.sh`
- A local `.env` file based on `.env.example`

No local Java, Maven, MySQL, or Redis installation is required. The RuoYi image uses a multi-stage build: Maven + JDK 17 compile the application, and a JRE 17 image runs the resulting JAR.

## Start MySQL and Redis

From the repository root:

```bash
cp .env.example .env
# Edit .env and set a local MYSQL_ROOT_PASSWORD.
bash scripts/start-infra.sh
```

The startup script stages the SQL files from `.workspace/ruoyi-vue/sql` into `.workspace/docker/mysql/init` in this order:

1. The single `ry_*.sql` main schema file.
2. `quartz.sql`.

The upstream SQL files are copied, not modified. The script stops if it cannot identify exactly one main SQL file or cannot find `quartz.sql`.

## Build and start RuoYi

After MySQL and Redis report healthy:

```bash
bash scripts/start-ruoyi.sh
```

This command builds the image from the local checkout in `.workspace/ruoyi-vue` and starts the `ruoyi` service. The build runs:

```bash
mvn -B -ntp -pl ruoyi-admin -am clean package -DskipTests
```

The runtime container uses JRE 17 and runs as a non-root user. The upstream RuoYi business source is not modified. Compose injects the container-specific MySQL and Redis addresses through Spring Boot environment-variable overrides:

- MySQL: `mysql:3306`
- Redis: `redis:6379`

The JDBC URL uses the database name from `MYSQL_DATABASE`. The database root password is read from `MYSQL_ROOT_PASSWORD`; do not commit `.env`.

Check startup:

```bash
docker compose ps
docker compose logs -f ruoyi
```

The application listens on container port 8080 and is published on `http://localhost:${RUOYI_HOST_PORT:-8080}` by default. A running container alone does not prove the API is ready; inspect the application logs and then verify an actual API endpoint before treating deployment as complete.

## Ports and container networking

| Service | Host address | Address from another Compose service |
|---|---|---|
| MySQL | `127.0.0.1:3307` | `mysql:3306` |
| Redis | `127.0.0.1:6380` | `redis:6379` |
| RuoYi | `http://127.0.0.1:8080` | `ruoyi:8080` |

Host ports can be changed in `.env`. Containers must use Compose service names, not `localhost`, to reach one another.

## Persistence and initialization

MySQL and Redis use named Docker volumes. MySQL's `/docker-entrypoint-initdb.d` scripts run only when its data directory is initialized for the first time. Changing staged SQL files does not re-run initialization against an existing volume.

For a deliberate clean reset of this local test environment only:

```bash
docker compose down -v
bash scripts/start-infra.sh
bash scripts/start-ruoyi.sh
```

**Warning:** `docker compose down -v` permanently deletes the local MySQL and Redis volume data.

## Useful commands

```bash
docker compose ps
docker compose logs -f mysql
docker compose logs -f redis
docker compose logs -f ruoyi
docker compose down
```

This is a local development/test environment. Do not expose these ports to an untrusted network or reuse these credentials in production.
