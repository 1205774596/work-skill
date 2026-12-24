---
name: auto-fix-mr
description: "自动探测 GitLab MR 的 CI 报错与 build-master-bot 审查评论并循环修复（最多 5 轮）"
---

# 自动修复 MR（CI 报错 + 审查意见）Workflow

## 前置参数
执行前向用户确认或从上下文读取以下参数：
- `PROJECT_ID`: GitLab 项目 ID 或路径（例如 `your-group/your-project`）
- `MR_IID`: 当前 MR 编号（例如 `456`）
- `BOT_USER`: 默认为 `build-master-bot`
- `PASS_KEYWORDS`: 机器人表示“无风险/通过”的关键词（例如 `LGTM`、`未发现风险`、`通过`）

## 核心约束（必须严格遵守）
1. **最大轮次限制：`MAX_ROUNDS = 5`**。维护从 `1` 开始的计数器 `round`，一旦 `round > 5`，**必须立即停止**，汇总剩余问题交还人工。
2. **CI 报错优先**：如果 `ci.status == "failed"`，必须先根据 `ci.failed_jobs[].log_tail` 定位并修复编译、Lint 或单测报错（若属于明显环境/基础设施故障如网络超时、镜像拉取失败，则不要瞎改代码，直接暂停并提示用户重试 CI）。
3. **无效风险直接终止**：结合完整代码上下文、调用链路、类型/数据约束及业务前提逐条核实机器人评论。如果 **CI 已通过**，且确认机器人的**全部问题**都属于**不会出现的风险**或**不可能复现的误报**，**不要为了迎合机器人做无意义改动**，直接终止循环并输出核实依据。
4. **高风险改动暂停确认**：如果修改会破坏核心业务逻辑或存在不确定性，暂停循环并向用户说明原因等待确认。
5. **每次推送前必须本地验证**：修改完成后必须先跑本地构建/单测，确认通过后才允许 `git push`。

## 执行循环

记录初始水位线 `SINCE` 为当前分支最近一次 commit 的 UTC 时间（`git log -1 --format=%cI`），令 `round = 1`。

当 `round <= 5` 时，按顺序执行以下步骤：

1. **探测 CI 状态与机器人评论**
   在终端运行轮询脚本：
   ```bash
   python3 scripts/poll_mr_bot.py \
     --project-id "$PROJECT_ID" \
     --mr-iid "$MR_IID" \
     --bot-user "build-master-bot" \
     --since "$SINCE" \
     --timeout 600 \
     --interval 20
   ```

2. **初步判断退出条件**
   - 如果 `status == "error"`：立刻停止并向用户报告错误。
   - 如果 `status == "timeout"` 且 `ci.status != "failed"` 且 `comments` 为空：说明 CI 正常且机器人无新风险，输出总结并**结束任务**。
   - 如果 `ci.status != "failed"` 且 `comments` 全部仅包含 `PASS_KEYWORDS`：输出通过总结并**结束任务**。

3. **分析 CI 报错与机器人评论**
   - **处理 CI 报错（若有）**：阅读 `ci.failed_jobs` 中的 `name`、`failure_reason` 和 `log_tail`，判断是代码问题还是 Runner/环境问题。若是环境问题，直接暂停并告知用户；若是代码问题，纳入本轮修复清单。
   - **核验机器人评论（若有）**：逐条阅读 `comments` 的 `file`、`line` 和 `body`，归类为：
     - **真实有效风险**：纳入本轮修复清单。
     - **不会出现 / 不可能复现**：记录排除依据，不修改代码。
     - **存疑 / 影响核心逻辑**：暂停并询问用户。
   - **退出判断**：如果 **没有需要修复的 CI 报错**，且**全部机器人评论**均被确认为“不会出现 / 不可能复现”，直接**停止循环并结束任务**，向用户逐条列出排除依据。

4. **执行修复与本地验证**
   - 一次性修复本轮清单中的所有 CI 报错和真实有效风险。
   - 运行本地构建/测试命令（如 `go test ./...`、`npm test` 等），确认通过。

5. **提交、推送并更新水位线**
   - 执行 `git add -A && git commit -m "fix: resolve CI and review bot issues (round $round/5)"`
   - 执行 `git push`
   - 更新 `SINCE` 为当前 UTC 时间：`date -u +"%Y-%m-%dT%H:%M:%SZ"`
   - 令 `round = round + 1`，进入下一轮探测。

## 超出 5 轮时的兜底动作
如果第 5 轮推送并再次探测后仍有未解决的 CI 报错或真实风险评论，立即停止循环，列出：
1. 前 5 轮分别修复了哪些 CI 报错和代码问题；
2. 当前仍失败的 Job 链接与核心报错日志、以及残留的机器人评论；
3. 已排除的误报项及建议人工介入的方向。
