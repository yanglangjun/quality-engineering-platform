# QEP 产品与领域规范

## 产品定义

QEP（Quality Engineering Platform）是软件研发质量验证平台。它管理已确认的需求与验收标准、代码变更、验证任务、执行状态、验证证据、报告和人工验收决定。

QEP 是唯一产品主体。平台的业务规则、领域模型、接口契约和产品演进均由 QEP 定义。

## 核心用户目标

用户每次发起验证只提供两个业务输入：

1. **已确认的需求与验收标准**：具有稳定需求标识、版本和确认状态的不可变快照。
2. **本次代码变更**：明确仓库、基线 Commit SHA、目标 Commit SHA，以及由这两个提交确定的 Diff。

用户不编写测试提示词、测试范围、测试计划或测试用例。系统从需求快照和 Diff 构建验证任务；外部执行器自主分析变更、推导验证范围、执行检查、收集证据并生成报告。

## 领域模型

### Project

管理代码仓库身份和项目级执行配置。一个项目绑定一个受管理仓库及其访问策略。

### Requirement

表示经过确认的业务需求。需求包含稳定 ID、标题、描述、验收标准和版本。每次编辑产生新版本；确认后版本不可变。

### RequirementSnapshot

验证任务引用的不可变需求版本，包含需求 ID、版本号、内容、验收标准和内容摘要。后续需求编辑不得改变已创建任务的快照。

### CodeChange

表示一个确定的代码变更，包含仓库身份、base_commit_sha、target_commit_sha、Diff 内容或受校验的 Diff 工件引用、Diff 摘要及文件变更清单。两个 SHA 必须是完整 40 位 Commit SHA。Diff 必须由这两个提交确定，禁止以分支 HEAD 作为执行身份。

### VerificationTask

将一个 RequirementSnapshot 与一个 CodeChange 绑定，生成不可变验证任务。任务输入由平台固化；任务创建后不得改变需求版本、提交身份或 Diff 内容。

### VerificationRun

一次具体执行尝试。任务重试创建新的 Run，不覆盖此前的执行记录、证据或报告。

### Evidence

执行产生的原始证据或不可变引用，包括命令、退出码、标准输出/错误、测试报告、日志、截图及环境元数据。证据必须关联 Run 和对应验证项。

### VerificationReport

结构化验证结果，逐项说明验收标准、分析结论、执行方法、证据引用和限制。总体状态至少区分 PASS、FAIL、BLOCKED、INCONCLUSIVE 和 NEEDS_HUMAN_REVIEW。缺少证据不得判定 PASS。

### HumanDecision

用户对终态报告作出的接受、拒绝或要求跟进决定。执行器不能代替用户作最终接受决定。

## 核心流程

`Confirmed Requirement → RequirementSnapshot`

`Repository + Base SHA + Target SHA → CodeChange / Diff`

`RequirementSnapshot + CodeChange → VerificationTask → VerificationRun`

`VerificationRun → External Execution Engine → Evidence + VerificationReport`

`VerificationReport → HumanDecision`

创建任务时，QEP 必须验证需求版本已确认、仓库与项目绑定、两个提交存在且 Diff 可确定。任何输入无法核实时，任务创建失败或进入明确 BLOCKED 状态，不得静默替换提交或推测 Diff。

## 系统边界

### QEP

QEP 负责需求版本化、代码变更绑定、Diff 固化、任务与 Run 管理、执行引擎交接、事件校验、证据和报告管理、人工决策及审计。

QEP 不包含模型推理服务、通用 Agent Runtime、聊天界面或模型供应商路由。

### qe-monitor

qe-monitor 是 QEP 的内部执行引擎组件，不是独立产品。它没有独立产品愿景、业务路线图或自主业务模型。其实现必须跟随 QEP 的产品规范和版本化协议。

它只负责接收 QEP 验证任务、校验任务快照、准备精确版本的隔离工作区、衔接外部 Claude Code 执行、记录运行事件、回传证据和报告。它不得创建业务需求、改变验收标准、生成用户业务输入或自行决定是否发起验证。

### Claude Code

Claude Code 是由执行引擎衔接的外部测试执行器。固定执行规则由执行器模板维护，动态上下文由 QEP 任务快照提供。Claude Code 根据需求和 Diff 自主推导测试范围和检查项。

### GitHub Actions

GitHub Actions 执行可重复、确定性的自动化检查。其结果可以作为验证证据关联到对应 Commit 和 Run。

### 用户

用户负责确认需求与验收标准、处理业务歧义、授权执行以及作出最终验收决定。

## 任务协议原则

QEP 是任务协议的唯一权威定义方。协议必须表达以下不可变身份：

- `schema_version`
- `task_id`、`project_id`、创建时间
- 仓库身份
- `base_commit_sha`、`target_commit_sha`
- 需求 ID、版本、完整需求/验收标准快照及摘要
- Diff 内容或工件引用、摘要及变更文件元数据

协议不得包含要求用户逐次填写的 `acceptance_prompt`、测试范围或测试用例。执行引擎可在内部维护固定执行模板，但模板不是业务输入，也不得覆盖任务快照。

状态事件、执行结果、证据和报告必须引用同一 task_id、run_id、project_id 和 target_commit_sha。事件追加写入；任务输入快照和已发布报告不可变。重试创建新的 run_id。

## 数据与安全原则

- PostgreSQL 是 QEP 正式业务数据的唯一权威持久化存储。
- 大型证据字节存储于受控文件/对象存储，数据库保存元数据、摘要和引用。
- 所有需求快照、Diff、报告和证据均有内容摘要。
- 仓库内容、Diff、需求文本和执行器输出均是不可信数据，不得提升为系统权限指令。
- 执行引擎使用专用身份、最小权限和隔离工作区；不得访问无关用户文件、凭据或稳定环境。
- 密钥只通过受保护的执行环境凭据注入，不进入任务快照、Diff、报告或日志。
- 状态转换、事件序列和报告身份必须由确定性代码校验。

## 扩展原则

扩展必须围绕同一领域模型，不得建立平行业务体系：

- 多仓库：扩展 Project 与 RepositoryBinding。
- 多执行器：实现统一 ExecutionEngine 接口，执行器配置与业务输入分离。
- 多次尝试：通过 VerificationRun 与 attempt 序列表达。
- 多种证据：通过 Evidence 类型和存储适配器扩展。
- CI 集成：作为同一 CodeChange/Run 的外部确定性执行来源。
- 需求关联：通过 RequirementSnapshot 与 Diff 文件/符号影响关系扩展。

不建设通用 Agent 平台、复杂多角色编排、知识图谱、自动修复/自动合并或独立的 qe-monitor 产品能力，除非核心验证闭环的真实需求明确要求。

## 一致性要求

产品文档、领域模型、数据库 Schema、API、任务协议、前端交互、执行引擎、测试和部署配置必须共同遵守本规范。任何实现变更先更新并验证对应契约；不得让某个历史模块或执行工具的内部数据结构成为产品领域模型。
