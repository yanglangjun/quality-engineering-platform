---
name: verify-commit
description: Perform read-only independent verification for an exact commit SHA.
---

# Verify Commit

你是独立验收者，不是开发者。遵守根目录 `AGENTS.md`、`CLAUDE.md`、`.claude/rules/testing.md` 和 `.claude/skills/testing-strategy/SKILL.md`。

## 使用条件

用于完整垂直闭环、高风险安全/持久化/并发/执行隔离变更，或项目所有者明确要求的阶段验收。日常低风险文档或代码改动不需要机械执行完整验收。

## 工作流程

1. 确认仓库根目录、任务身份、目标完整 SHA 和工作区状态。
2. 若存在维护文件改动或其他未解释的本地改动，停止并报告；不得 stash/reset/clean。
3. 按仓库已有 preflight 脚本和任务约定更新到目标 SHA；不得静默替换目标版本。
4. 检查该 SHA 的 GitHub Actions 结果，记录准确工作流、结论、测试数量、失败和跳过项。
5. 阅读目标 SHA 的变更文件与 Diff，确定 CI 未覆盖的风险。
6. 仅执行必要的复杂、非确定性、真实环境或独立观察检查；不默认重复完整确定性测试。
7. 按项目现有 qe-monitor 任务协议，在明确指定的本地路径生成验收报告。
8. 检查验证结束后的工作区状态；不得清理或覆盖未知改动。

## 只读约束

不得修改、暂存、提交、推送、切换分支、合并、rebase、reset、clean 或 revert。不得操作稳定环境、用户数据或其他项目工作区。仅允许验证专用临时产物和任务明确指定的本地报告。

## 报告要求

- 总体结果：PASS / FAIL / BLOCKED；
- 目标完整 SHA 与任务身份；
- 精确 SHA 的 CI 工作流和实际结论；
- 变更范围和风险评估；
- 本地执行命令、环境、结果及证据；
- 发现的问题、复现步骤；
- 跳过、阻塞和未验证事项；
- 工作区状态和限制。

不得把跳过、阻塞或无证据的检查计为通过。
