# QEP 执行引擎交接协议与部署

本文件描述 QEP 与内部执行引擎 qe-monitor 之间的部署关系。产品和协议权威来源为 [QEP 产品与领域规范](../PRODUCT_SPECIFICATION.md)。

## 1. 责任边界

QEP 定义并创建不可变 VerificationTask，负责任务身份、需求快照、代码变更、Diff、生命周期和验收结果。qe-monitor 是 QEP 内部执行引擎，只消费 QEP 协议、准备隔离工作区、衔接外部 Claude Code、回传事件/证据/报告。

qe-monitor 不定义独立业务任务类型、需求模型或产品路线图。

## 2. 任务输入

任务快照包含：
- schema_version、task_id、project_id、created_at；
- repository_url；
- base_commit_sha、target_commit_sha；
- requirement_snapshot：需求 ID、版本、标题、描述、验收标准和内容摘要；
- code_change：Diff 摘要、Diff 内容/工件引用、文件变更清单及内容摘要。

任务不包含用户逐次编写的 acceptance_prompt、测试计划或测试用例。执行引擎可使用内部固定执行模板，模板不属于业务输入。

## 3. 不可变性和校验

执行引擎必须校验 Schema 版本、任务 ID、仓库身份、SHA 格式、需求快照摘要、Diff 摘要和任务内容摘要。执行时必须检出 target_commit_sha，并验证 base_commit_sha 与目标提交关系。不得以分支 HEAD 替代指定提交。

任务输入创建后不可修改。执行状态通过追加事件表达。每次执行尝试有独立 run_id；报告必须引用 task_id、run_id、project_id 和 target_commit_sha。

## 4. 生命周期

任务状态：queued、claimed、prepared、running、completed、failed、blocked、cancelled。

执行状态与验证结论分离。执行完成不代表验证通过。验证结论：PASS、FAIL、BLOCKED、INCONCLUSIVE、NEEDS_HUMAN_REVIEW。

## 5. 安全

执行环境使用专用 OS 身份、最小权限、隔离工作区和凭据注入。仓库、Diff、需求文本及执行器输出均视为不可信数据。密钥不得写入任务文件、日志、证据或报告。源代码默认只读；任何写操作必须由 QEP 明确授权且仅限临时工作区。
