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

## 5. CI 与独立验证接力

CI 与 Claude Code 是互补关系，不是替代关系：GitHub Actions 执行可重复、确定性的标准检查；Claude Code 在其后基于相同目标 Commit 的需求快照和 Diff 进行独立补充验证。CI success 是自动接力的前置条件，不等于最终验收通过。

### 5.1 当前线上阶段：人工触发

当前线上运行流程处于 Stage 2：qe-monitor 已集成到 QEP，用户在“Claude 独立测试”页面粘贴提示词并人工点击触发。这个入口便于当前功能测试，但 CI 等待依赖操作者自觉，不能作为可靠的系统闸门。Stage 1 曾由操作者在线下本地手动运行 Claude Code。

### 5.2 目标阶段：CI 成功后自动接力

Stage 3 规划采用以下流程：

1. 代码变更绑定不可变的 base/target SHA，QEP 固化精确 Diff 和已确认需求快照。
2. GitHub Actions 对目标 SHA 执行确定性检查。
3. GitHub webhook 通知 QEP 检查状态变化。
4. QEP 将 webhook 视为通知，按仓库和精确 target SHA 查询 GitHub 权威 Check Runs/status，并核对配置的全部 required checks。
5. 只有全部 required checks 均已完成且结论为 `success`，才允许进入提示词生成和任务派发。
6. QEP 根据不可变需求快照和精确 Diff 自动生成执行提示词，记录模板版本和内容摘要。
7. QEP 以幂等任务身份派发给 qe-monitor；Claude Code 执行独立验证，结果经校验后回传 QEP。

任何 required check 为 pending、queued、in_progress、缺失、unknown 或非 success 结论时，必须 fail closed：不派发 Claude 任务、不创建 VerificationRun，也不产生 VerificationReport。这是执行前闸门，而不是启动执行后将结果标记为 BLOCKED。

Webhook 可能重投或乱序，不能直接依据事件载荷作派发决定。处理时必须重新查询精确 SHA 的权威状态，并在入队前再次检查；通过 delivery ID 去重，并对同一仓库、目标 SHA、需求快照、Diff 和 gate policy 的逻辑任务实施幂等保护。状态不完整或有歧义时等待后续通知或协调重试。

### 5.3 提示词生成失败与人工兜底

自动路径不要求用户粘贴逐次提示词。Diff 缺失或提示词生成失败时，不得派发任务或生成验证报告；应记录可运维诊断并允许安全重试。Stage 2 的人工入口保留为兜底入口，但作为自动接力故障恢复时，仍必须先重新确认该目标 SHA 的全部 required checks 成功。人工入口不是绕过 CI 闸门的隐式通道。

以上 Stage 3 为规划目标，不代表当前线上已经具备 webhook 自动触发、CI 闸门或 Diff 自动生成提示词能力。详细决策见 [ADR-004](../decisions/ADR-004-ci-gated-independent-verification.md)。

## 6. 持久化与可靠性

PostgreSQL 保存全部正式业务实体和状态；大型证据内容存储于受控 Artifact Store。任务输入快照、Diff、Run 事件、报告和证据引用具备摘要及不可变约束。重试创建新 Run。外部事件按 task_id、run_id 和单调序列号幂等接收。

## 7. 扩展点

扩展仅通过明确的领域接口实现：RepositoryProvider、DiffProvider、ExecutionEngine、ArtifactStore、EvidenceParser 和 CI Result Adapter。新增实现必须复用同一任务和报告模型，不得引入平行业务协议或独立执行引擎产品规划。
