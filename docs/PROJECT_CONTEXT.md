# QEP 项目上下文

- 最后更新：2027-01-01
- 权威来源：当前 `main`、PRD、架构文档、代码和精确 SHA 的验证证据。

## 当前定位

QEP 当前收敛为 AI 辅助独立测试平台。近期唯一产品目标是：让 Claude 根据已确认需求与验收标准、本次代码 Diff，自主推导测试范围、执行验证、收集证据并生成验收报告。

每次测试的两个业务输入：
1. 已确认的需求与验收标准；
2. 本次代码 Diff（绑定完整 Commit SHA）。

用户不再逐次编写测试提示词、测试范围或测试用例。模型配置、运行环境、固定工具和执行脚手架属于系统配置。

## 当前实现事实

- 仓库已有独立 Claude 验收与 qe-monitor 任务/报告传递能力。
- 当前任务协议仍含 `acceptance_prompt`，与目标输入模型存在差距。
- PostgreSQL 持久化基础和部分独立验收数据模型已存在。
- GitHub Actions 承担确定性测试；Claude 负责必要的独立验收。
- 本轮文档治理不代表上述产品闭环已完成，也不代表 A1 等待中的独立验收已通过。

## 近期非目标

暂停完整质量管理平台、API Discovery 扩张、测试资产管理扩张、复杂 Agent 编排、策略优化、知识图谱、分布式 Worker 和自研聊天 UI。除非闭环实现明确证明必要，否则不启动这些方向。

## 研发边界

- ChatGPT：规划、实现、维护文档并提交到 `main`。
- Claude Code：只读独立验收，不修改或提交项目文件。
- qe-monitor：负责独立验收任务的传递和报告回收。
- 项目所有者：确认需求、验收标准和产品决策，作最终接受决定。

## 重要安全约束

不操作稳定 QEP 服务、稳定数据库、持久化工作区或其他项目工作区。任何临时验证都必须使用隔离、可识别的测试环境。不要执行未经授权的数据库清理、容器卷删除、Git reset/clean 等破坏性操作。

## 文档入口

从 [README](../README.md) 开始；当前需求见 [PRD](PRD.md)，架构见 [ARCHITECTURE](architecture/ARCHITECTURE.md)，研发流程见 [DEVELOPMENT](development/DEVELOPMENT.md)，有效技术决策见 [DECISIONS](decisions/DECISIONS.md)。通用研发规范见 [knowledge-base](../knowledge-base/README.md)。
