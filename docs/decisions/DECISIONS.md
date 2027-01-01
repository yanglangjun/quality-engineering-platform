# QEP 有效技术决策

本文只索引当前仍需遵守的决策。详细决策记录保留在对应 ADR 中；若决策与当前 PRD 冲突，以项目所有者最新确认的产品方向为准。

| 决策 | 当前规则 | 依据 |
|---|---|---|
| 主分支 | `main` 是唯一共享开发分支；ChatGPT 提交维护文件，Claude Code 只读验收 | [AGENTS.md](../../AGENTS.md)、[DEVELOPMENT.md](../development/DEVELOPMENT.md) |
| 精确版本 | 每次验收绑定完整 Commit SHA；不得用移动分支替代 | [CLAUDE.md](../../CLAUDE.md) |
| 平台与模型边界 | QEP 管理任务、状态、报告和证据；Claude Code 通过 qe-monitor 作为外部测试执行器；QEP 不内置大模型客户端或通用 Agent Runtime | [PRD](../PRD.md)、[ARCHITECTURE](../architecture/ARCHITECTURE.md) |
| 确定性测试 | 可重复测试优先进入 GitHub Actions；Claude Code 补充 CI 未覆盖风险 | [知识库：测试与独立验收](../../knowledge-base/05-测试与独立验收.md) |
| 环境隔离 | 稳定环境与测试环境分离；未经授权不得重置数据库、卷或工作区 | [ADR-002](ADR-002-stable-and-sandbox-environments.md) |
| 数据库 | PostgreSQL 是正式业务记录权威源；新业务库按迁移初始化，不导入历史 SQLite/JSON/JSONL 业务记录 | [Persistence Architecture](../architecture/PERSISTENCE_ARCHITECTURE.md)、[ADR-004](../architecture/ADR-004-no-historical-data-migration.md) |
| 持久化工具 | SQLAlchemy Core、Alembic、psycopg 3；保持同步事务边界 | [ADR-003](../architecture/ADR-003-postgresql-persistence-tooling.md) |
| P1 数据访问 | 使用 SQLAlchemy Core 和 PostgreSQL 任务队列，不在 P1 引入 ORM | [ADR-005](../architecture/ADR-005-p1-persistence-implementation-decisions.md) |

## 决策维护

新决策只在确有需要时增加。已经被替代的决策应明确标记 Superseded，不得继续作为当前实现依据。不要为每个实现批次创建一份新的架构文档。
