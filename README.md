# QEP｜研发质量验证平台

QEP（Quality Engineering Platform）是一个面向软件研发过程的质量验证平台。平台管理需求与验收标准、代码变更、独立测试任务、执行状态、验证报告及证据。

当前的独立测试由外部测试执行器 Claude Code 完成：QEP 通过 qe-monitor 交接测试任务，Claude Code 分析指定代码变更、执行验证并生成报告，QEP 接收和管理任务状态与验证结果。

**QEP 当前没有内置大模型客户端或通用 Agent 运行时。** Claude Code 是通过外部 qe-monitor 集成的测试执行工具，不是运行在 QEP 进程内的模型能力。

## 当前产品目标

围绕已确认的需求与验收标准，以及本次代码变更，建立可追溯的独立测试闭环：

1. 获取已确认的需求与验收标准。
2. 获取本次代码 Diff，并锁定对应的完整 Commit SHA。
3. 将测试任务交给外部 Claude Code 测试执行器。
4. 由 Claude Code 分析变更影响、推导测试范围并执行允许的验证。
5. 收集测试日志、执行结果和其他证据。
6. 生成结构化验收报告，并将报告与需求版本、Diff、Commit SHA 关联。

每次测试的两个业务输入是：
- 已确认的需求与验收标准；
- 本次代码 Diff。

测试范围、测试计划和具体检查项由外部测试执行器根据输入推导，不要求用户逐次编写测试提示词或测试用例。模型、工具、运行环境、权限和固定执行脚手架属于执行侧配置。

## 当前实现与目标的区别

当前实现已具备 Claude 独立验收、qe-monitor 任务传递、精确 SHA 绑定、报告回传和部分持久化能力。现有任务协议仍包含人工提供的 `acceptance_prompt`，尚未完整实现由需求快照与 Diff 自动生成测试上下文的目标流程。

需求版本快照、Diff 自动绑定及相关任务流程属于后续实现目标，不应视为已经完成。QEP 当前不提供内置模型调用或 Agent 编排能力。

## 文档入口

- [产品需求 PRD](docs/PRD.md)：当前产品目标、范围和验收标准。
- [系统架构](docs/architecture/ARCHITECTURE.md)：平台、外部测试执行器与集成边界。
- [开发与协作说明](docs/development/DEVELOPMENT.md)：仓库开发、CI 和独立验收流程。
- [项目上下文](docs/PROJECT_CONTEXT.md)：当前实现事实和关键约束。
- [技术决策](docs/decisions/DECISIONS.md)：仍有效的项目决策。
- [AI 研发知识库](knowledge-base/README.md)：与 QEP 产品解耦的通用 AI/Vibecoding 研发方法。

## 仓库原则

- 只围绕当前独立测试闭环推进，不提前建设完整质量管理平台。
- GitHub Actions 负责可重复、确定性的自动化测试；Claude Code 负责 CI 未覆盖且确有必要的独立验证。
- Claude Code 通过 qe-monitor 接收任务并回传报告；只读验收，不修改、提交或推送项目代码。
- 所有验收结论必须绑定精确 Commit SHA，并区分事实、推断、失败、阻塞和跳过。
- 不操作稳定环境、现有数据库或用户工作区，除非另有明确授权。
