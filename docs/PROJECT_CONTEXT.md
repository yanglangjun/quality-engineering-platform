# QEP 项目上下文

- 最后更新：2027-01-01
- 权威来源：当前 `main`、PRD、架构文档、代码和精确 SHA 的验证证据。

## 当前定位

QEP 是一个软件研发质量验证平台，负责管理需求与验收标准、代码变更、独立测试任务、执行状态、验证报告及证据。

当前独立测试通过外部 qe-monitor 集成 Claude Code 完成。QEP 本身不内置大模型客户端、模型推理服务或通用 Agent 运行时。

产品目标是围绕两个业务输入建立独立测试闭环：
1. 已确认的需求与验收标准；
2. 本次代码 Diff（绑定完整 Commit SHA）。

外部 Claude Code 测试执行器根据任务输入分析变更、推导测试范围、执行允许的验证、收集证据并生成报告。模型、工具和运行环境由外部执行侧提供。

## 当前实现事实

- 仓库已有 Claude 独立验收与 qe-monitor 任务/报告传递能力。
- 当前任务协议仍包含人工提供的 `acceptance_prompt`。
- 需求/验收标准快照与本次 Diff 自动绑定尚未完整实现。
- PostgreSQL 持久化基础和部分独立验收数据模型已存在。
- GitHub Actions 承担确定性测试；Claude Code 负责必要的独立验收。
- 当前能力不等于完整产品闭环已经完成；A1 等待中的独立验收也不能因文档更新而视为通过。

## 平台与外部执行器边界

- QEP：需求与任务上下文管理、任务创建和交接、状态与报告管理、证据追溯。
- qe-monitor：消费任务、准备仓库和执行环境、衔接外部测试执行器、回传状态与报告。
- Claude Code：独立分析代码变更、推导测试范围、执行验证并生成报告。
- GitHub Actions：执行可重复、确定性的自动化测试。
- QEP 不负责在自身进程中调用大模型，也不提供通用 Agent 编排。

## 近期非目标

不建设 QEP 内置模型调用或 Agent Runtime、多 Agent 编排、自研聊天 UI、完整质量管理平台、API Discovery 扩张、测试资产管理扩张、复杂策略优化、知识图谱和分布式 Worker。除非当前闭环实现明确证明必要，否则不启动这些方向。

## 研发边界

- ChatGPT：规划、实现、维护文档并提交到 `main`。
- Claude Code：作为外部独立测试执行器，只读验收，不修改或提交项目文件。
- qe-monitor：负责独立验收任务的传递和报告回收。
- 项目所有者：确认需求、验收标准和产品决策，作最终接受决定。

## 重要安全约束

不操作稳定 QEP 服务、稳定数据库、持久化工作区或其他项目工作区。任何临时验证都必须使用隔离、可识别的测试环境。不要执行未经授权的数据库清理、容器卷删除、Git reset/clean 等破坏性操作。

## 文档入口

从 [README](../README.md) 开始；当前需求见 [PRD](PRD.md)，架构见 [ARCHITECTURE](architecture/ARCHITECTURE.md)，研发流程见 [DEVELOPMENT](development/DEVELOPMENT.md)，有效技术决策见 [DECISIONS](decisions/DECISIONS.md)。通用研发规范见 [knowledge-base](../knowledge-base/README.md)。
