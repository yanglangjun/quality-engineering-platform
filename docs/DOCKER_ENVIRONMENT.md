# Local Docker Environment

This stage provisions only the dependencies required by the RuoYi system under test: MySQL and Redis. The RuoYi application container will be added after the database baseline is verified.

## Prerequisites

- Docker Engine
- Docker Compose plugin
- RuoYi source downloaded by `./scripts/bootstrap-ruoyi.sh`

No local Java, Maven, MySQL, or Redis installation is required for this stage.

## Start

From the repository root:

```bash
cp .env.example .env
# Edit .env and set a local MYSQL_ROOT_PASSWORD.
./scripts/start-infra.sh
```

The startup script stages the SQL files from `.workspace/ruoyi-vue/sql` into `.workspace/docker/mysql/init` in this order:

1. The single `ry_*.sql` main schema file.
2. `quartz.sql`.

The upstream SQL files are copied, not modified. The script stops if it cannot identify exactly one main SQL file or cannot find `quartz.sql`.

## Ports and container networking

| Service | Host address | Address from another Compose service |
|---|---|---|
| MySQL | `127.0.0.1:3307` | `mysql:3306` |
| Redis | `127.0.0.1:6380` | `redis:6379` |

Host ports can be changed in `.env`. The RuoYi container must use the Compose service names `mysql` and `redis`, not `localhost`.

## Persistence and initialization

MySQL and Redis use named Docker volumes. MySQL's `/docker-entrypoint-initdb.d` scripts run only when its data directory is initialized for the first time. Changing staged SQL files does not re-run initialization against an existing volume.

For a deliberate clean reset of this local test environment only:

```bash
docker compose down -v
./scripts/start-infra.sh
```

**Warning:** `docker compose down -v` permanently deletes the local MySQL and Redis volume data.

## Useful commands

```bash
docker compose ps
docker compose logs -f mysql
docker compose logs -f redis
docker compose down
```

This is a local development/test environment. Do not expose these ports to an untrusted network or reuse these credentials in production.
