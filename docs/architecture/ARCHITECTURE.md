# QEP 系统架构

架构权威定义见 [产品与领域规范](../PRODUCT_SPECIFICATION.md)。本文定义系统分层和运行边界。

## 1. 系统组成

`QEP Web/API → PostgreSQL + Artifact Store → QEP Task Dispatcher → qe-monitor → Claude Code`

GitHub 提供仓库、Commit 和 Diff 来源；GitHub Actions 提供确定性自动化结果。QEP 接收执行引擎返回的事件、证据和报告，并提供用户验收界面。

## 2. QEP 内部分层

- **Presentation/API**：项目、需求、代码变更、验证任务、Run、报告和人工决策 API。
- **Application**：需求确认、快照创建、Diff 解析与固化、任务创建、调度、事件接收和验收流程。
- **Domain**：Project、Requirement、RequirementSnapshot、CodeChange、VerificationTask、VerificationRun、Evidence、VerificationReport、HumanDecision。
- **Infrastructure**：PostgreSQL、GitHub 客户端、文件/对象存储、任务 Inbox/传输适配器和执行引擎适配器。

领域层不依赖 Claude、SDK、模型供应商或本地执行环境。

## 3. 执行引擎边界

qe-monitor 是 QEP 内部执行引擎组件，不是独立产品。QEP 定义任务 Schema、事件 Schema、报告 Schema、状态机和版本兼容规则；qe-monitor 只实现消费、校验、仓库准备、隔离、外部执行器调用、事件与报告回传。

Claude Code 的固定执行模板由执行器侧维护。QEP 传递完整需求快照与 Diff 上下文，不要求用户编写 prompt。执行器输出必须经过 QEP 的身份、Schema、摘要和证据校验。

## 4. 核心数据流

1. 用户确认一个 Requirement 版本。
2. QEP 创建不可变 RequirementSnapshot。
3. 用户选择一次代码变更；QEP 校验仓库和完整 base/target SHA，获取并固化 Diff。
4. QEP 创建 VerificationTask，绑定两个不可变输入。
5. QEP 通过版本化协议派发任务。
6. qe-monitor 消费任务，校验快照，准备精确目标 SHA 的隔离工作区。
7. Claude Code 分析需求和 Diff，自主推导验证范围、执行检查并产出证据和报告。
8. qe-monitor 回传 Run 事件、证据和报告。
9. QEP 校验并持久化结果，用户作出最终决定。

## 5. 持久化与可靠性

PostgreSQL 保存全部正式业务实体和状态；大型证据内容存储于受控 Artifact Store。任务输入快照、Diff、Run 事件、报告和证据引用具备摘要及不可变约束。重试创建新 Run。外部事件按 task_id、run_id 和单调序列号幂等接收。

## 6. 扩展点

扩展仅通过明确的领域接口实现：RepositoryProvider、DiffProvider、ExecutionEngine、ArtifactStore、EvidenceParser 和 CI Result Adapter。新增实现必须复用同一任务和报告模型，不得引入平行业务协议或独立执行引擎产品规划。
