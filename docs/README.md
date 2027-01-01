# QEP 文档导航

本目录集中存放 QEP 产品、架构、开发、决策和运行维护文档。项目入口请先阅读根目录 [README](../README.md)。

## 产品与项目上下文

- [产品需求与验收标准（PRD）](PRD.md)：当前唯一产品目标、范围和验收标准。
- [项目上下文](PROJECT_CONTEXT.md)：当前实现事实、近期约束和协作边界。

## 架构与技术设计

- [系统架构](architecture/ARCHITECTURE.md)：当前产品闭环的组件边界和目标架构。
- [持久化架构](architecture/PERSISTENCE_ARCHITECTURE.md)：PostgreSQL、领域持久化、事务与证据存储设计。
- [ADR-003：PostgreSQL 持久化工具链](architecture/ADR-003-postgresql-persistence-tooling.md)
- [ADR-004：不迁移历史业务数据](architecture/ADR-004-no-historical-data-migration.md)
- [ADR-005：P1 持久化实施决策](architecture/ADR-005-p1-persistence-implementation-decisions.md)

## 开发与运行维护

- [开发与协作说明](development/DEVELOPMENT.md)：开发角色、CI 与 Claude 独立验收流程。
- [Claude 任务 Inbox 部署与交接协议](development/CLAUDE_TASK_INBOX_DEPLOYMENT.md)：当前 QEP 与 qe-monitor 的实际协议和部署约束。
- [被测 RuoYi 基线](TARGET_BASELINE.md)：固定上游仓库、Commit SHA 和测试基线。

## 决策记录

- [有效技术决策索引](decisions/DECISIONS.md)：当前仍有效的项目决策。
- [ADR-002：稳定环境与测试沙箱隔离](decisions/ADR-002-stable-and-sandbox-environments.md)

## 通用研发知识库

与 QEP 产品解耦的 AI 辅助研发与 Vibecoding 方法论位于仓库根目录的 [knowledge-base](../knowledge-base/README.md)。
