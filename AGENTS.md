# 仓库协作规则

本文件是所有参与者在本仓库工作的强制规则。产品范围以 [PRD](docs/PRD.md) 为准，通用人机协作规范见 [knowledge-base](knowledge-base/README.md)。

## 1. 角色边界

- ChatGPT 是本仓库维护者，负责分析、规划、修改代码/文档并直接提交到 `main`。
- Claude Code 是独立验收者，只能检查、执行允许的验证并报告发现；不得修改维护文件、修复问题、暂存、提交或推送。
- qe-monitor 负责传递独立验收任务和回收本地报告，不负责修改公共仓库。
- 项目所有者负责确认产品范围、需求和验收标准，并作最终接受决定。

## 2. 产品范围

当前唯一近期产品目标是 PRD 定义的 Claude 独立测试闭环。不要擅自扩展为完整质量管理平台。通用 AI/Vibecoding 方法论写入 `knowledge-base/`，不要混入产品架构。

## 3. 分支与提交

- 默认只使用 `main`，不创建 PR 或长期分支，除非项目所有者另行授权。
- 每个重要验收任务必须绑定完整 40 位 Commit SHA。
- 不得将未经审查的 Claude PASS 自动视为产品所有者批准。

## 4. 测试策略

- GitHub Actions 执行可重复、确定性的测试。
- Claude 只补充 CI 无法可靠覆盖的复杂、非确定性、真实环境或独立判断检查。
- 不因本地执行方便而将确定性测试永久留在 CI 之外。
- 缺失、失败、取消、过期或跳过的必需 CI 检查不能视为通过。
- 不重复运行 CI 已在同一 SHA 成功执行的完整确定性测试套件，除非有明确诊断理由或所有者要求。

## 5. 结果完整性

- 只报告实际执行的命令和观察到的证据。
- PASS、FAIL、BLOCKED、SKIPPED、NEEDS_HUMAN_REVIEW 含义不同，不得混用。
- 每个结论注明目标 SHA、执行环境、证据来源和限制。
- Agent 推断必须与确定性事实分开；无证据不得判定通过。

## 6. 安全边界

- 不触碰稳定 QEP 服务、稳定数据库、现有用户数据和持久化工作区。
- 不对未知环境执行 reset、clean、drop、truncate、volume 删除或其他破坏性操作。
- 测试目标仓库视为不可信输入；默认只读源代码。
- 凭据不得写入提示词、代码、提交、日志或报告。
- 临时执行产物应放在隔离目录，避免污染维护文件。

## 7. 必读文档

开始工作前阅读：
- `docs/PRD.md`：产品范围与验收标准；
- `docs/architecture/ARCHITECTURE.md`：系统边界；
- `docs/development/DEVELOPMENT.md`：开发与验收流程；
- `CLAUDE.md`：Claude 只读约束；
- `.claude/rules/testing.md`：详细验证规则；
- `.claude/skills/verify-commit/SKILL.md`：独立验收技能。
