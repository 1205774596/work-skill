---
name: backend-mr-delivery
description: "后端 Go 项目 MR 全流程交付：合并 main 到当前分支、更新 ChangeLog.md、Go 测试与 Lint 校验、提交推送并创建 MR；使用 poll_mr_bot.py 联合监听 CI 与 build-master-bot 审查评论并闭环修复；通过后触发 Jenkins 合并，并使用渐进轮询脚本（10s→20s→30s）监听 merge-bot 评论与合并状态，最多循环 10 轮。"
---

# 后端 MR 全流程交付（ChangeLog + CI/审查修复 + Jenkins 合并闭环）

本技能整合 `mr-delivery` 与 `auto-fix-mr` 的能力，专为后端（Go）仓库提供从代码同步、本地验证、提单到 CI 与 `build-master-bot` 联合监听修复、Jenkins 自动合并及合并后 `merge-bot` 评论处理的端到端闭环。

## 核心约束（必须严格遵守）

1. **最大循环上限：`MAX_ROUNDS = 10`**。维护从 `1` 开始的计数器 `round`（每次修复重推、或回复 `merge-bot` 后重试 Jenkins 合并均计为 1 轮）。一旦 `round > 10`，**必须立即停止**，汇总已修复项、残留问题与建议人工介入方向。
2. **只提交作用域内的目标变更**：先看 `git status -s --untracked-files=no`，按明确文件路径 `git add`，严禁盲目 `git add -A`。禁止执行 `git reset --hard`、`git clean -fd` 或 `git checkout --`。
3. **CI 报错优先与基础设施故障识别**：若 CI 失败属于明显环境/基础设施故障（网络超时、镜像拉取失败、Runner 异常等），**不要盲目改代码**，直接暂停并提示用户重试 CI。
4. **机器人评论核验原则（不迎合误报）**：结合完整代码上下文、调用链路、类型/数据约束及业务前提逐条核实 `build-master-bot` / `merge-bot` 评论：
   - **真实有效风险**：纳入本轮修复清单，与 CI 报错一次性一起修复。
   - **不会出现 / 不可能复现的误报**：记录排除依据，**不做无意义的迎合改动**。
   - **高风险 / 影响核心业务逻辑 / 存疑**：暂停循环并向用户说明原因等待确认。
5. **每次推送前必须完成后端本地校验**：修改代码后必须通过格式化、单测与 `golangci-lint` 校验才允许 `git push`。
6. **凭据与 PowerShell 兼容**：严禁打印或写入 `GITLAB_TOKEN`、`JENKINS_USER`、`JENKINS_TOKEN`；Windows PowerShell 5.1 中命令用 `;` 分隔并检查 `$LASTEXITCODE`，执行前加载 User 级 `GITLAB_URL` 与 `GITLAB_TOKEN`。

---

## 关联脚本

- **CI 与 `build-master-bot` 联合监听脚本（来自 `auto-fix-mr`）**：
  `scripts/poll_mr_bot.py`
- **Jenkins 合并脚本（来自 `jenkins-merge-mr`）**：
  `../jenkins-merge-mr/scripts/trigger_merge.ps1`
- **合并后 MR 评论与合并状态渐进轮询脚本（`10s -> 20s -> 30s`）**：
  `scripts/poll_mr_comments.py`
- **自动回复 MR / 讨论串脚本**：
  `scripts/reply_mr_comment.py`

---

## 执行流程

### 第 1 步：合并 `main` 到当前分支并更新 `ChangeLog.md`

1. **在编写 `ChangeLog.md` 之前，先将最新 `origin/main` 合并到当前 MR 分支**：
   ```powershell
   git branch --show-current
   git status -s --untracked-files=no
   git fetch origin main
   git merge origin/main
   ```
   - 若出现冲突（含 `ChangeLog.md`），先解决冲突并完成合并提交。
2. 读取 `ChangeLog.md` 的 `## [Unreleased]` 区块及 `git diff --stat origin/main...HEAD`，在对应分类（`### Added` / `### Changed` / `### Fixed`）补充清晰简洁的变更说明，确保同类三级标题不重复。

### 第 2 步：后端本地测试、Lint 校验与推送创建 MR

1. 对修改的 Go 文件格式化，并运行测试、`go vet` 与增量 `golangci-lint`：
   ```powershell
   gofmt -w <changed-go-files>
   go test -count=1 ./...
   if ($LASTEXITCODE -eq 0) { go vet ./... }
   if ($LASTEXITCODE -eq 0) { golangci-lint run --new-from-rev=origin/main ./<changed-pkg>/... }
   if ($LASTEXITCODE -eq 0) { golangci-lint run --new-from-rev=origin/main --enable=unused,ineffassign,wastedassign,ireturn,nestif,dupl ./<changed-pkg>/... }
   ```
2. 记录初始 UTC 水位线 `$since`，按明确路径暂存、提交并推送创建（或复用）指向 `main` 的 MR：
   ```powershell
   $since = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")
   git add <scoped-files>
   git commit -m "<type>(<scope>): <concise summary>"
   git push -u origin HEAD -o merge_request.create -o merge_request.target=main -o "merge_request.title=<type>(<scope>): <concise summary>"
   ```
3. 确认 GitLab `PROJECT_ID`（如 `your-group/your-project`）、Jenkins 数字项目 ID（如 `1001`）与 `MR_IID`。

---

### 第 3 步：CI + 审查联合闭环与 Jenkins 合并（`round = 1..10`）

当 `round <= 10` 时，依次执行：

#### 3.1 联合监听 CI 与 `build-master-bot`（等待两者结束）
```powershell
$env:GITLAB_URL = [Environment]::GetEnvironmentVariable("GITLAB_URL", "User")
$env:GITLAB_TOKEN = [Environment]::GetEnvironmentVariable("GITLAB_TOKEN", "User")
python scripts/poll_mr_bot.py --project-id "<GITLAB_PROJECT_ID>" --mr-iid "<MR_IID>" --bot-user "build-master-bot" --since "$since" --timeout 600 --interval 20
```

根据返回结果一次性决策：
- **`status == "error"`**：立即停止并向用户报告错误。
- **可直接进入合并（跳过修复）**：
  - `status == "timeout"` 且 `ci.status != "failed"` 且 `comments` 为空；或
  - `ci.status != "failed"` 且 `comments` 全部为通过关键词（如 `LGTM`、`未发现风险`、`通过`）；或
  - `ci.status != "failed"` 且逐条核实后**全部 `build-master-bot` 评论均属于不会出现的误报**（记录排除依据）。
  -> 直接进入 **3.2**。
- **需要修复**：
  - 若 `ci.status == "failed"` 属于明显基础设施/Runner 故障：暂停并提示人工重试 CI。
  - 若存在代码/测试/Lint 报错或**真实有效风险评论**：将两者合并为本轮修复清单，一次性修复并通过第 2 步的后端本地校验，提交推送（`fix: resolve CI and review bot issues (round $round/10)`），更新 `$since` 为当前 UTC 时间，令 `round = round + 1`，**回到 3.1**。
  - 若涉及高风险或核心业务取舍：暂停并向用户确认。

#### 3.2 触发 Jenkins 合并代码
1. 记录合并前的水位线：`$since = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")`
2. 执行 Jenkins 合并：
   ```powershell
   powershell -ExecutionPolicy Bypass -File "<jenkins-merge-mr-dir>/scripts/trigger_merge.ps1" -ProjectId <JENKINS_PROJECT_ID> -MrId <MR_IID>
   ```

#### 3.3 监听 MR 评论与合并状态（`10s -> 20s -> 30s`）
```powershell
python "<skill-dir>/scripts/poll_mr_comments.py" --project-id "<GITLAB_PROJECT_ID>" --mr-iid "<MR_IID>" --bot-user "merge-bot" --since "$since" --timeout 600
```
- **`status == "merged"`**：合并成功，退出循环并输出总结报告。
- **`status == "closed"` / `"error"` / `"timeout"`**：停止循环并向用户汇报当前状态。
- **`status == "comment_received"`（`merge-bot` 评论不能合并）**：
  - 结合代码核实原因，判断是否需要修改：
    1. **不需要修改**：调用 `reply_mr_comment.py` 自动回复该 `discussion_id` 说明依据，令 `round = round + 1`，回到 **3.2** 再次触发 Jenkins 合并并继续监听评论。
    2. **确认需要修改**：修复并本地跑通 Go 测试与 Lint 后提交推送，更新 `$since`，令 `round = round + 1`，回到 **3.1** 重新联合监听 CI 与 `build-master-bot` -> Jenkins 合并 -> 监听 `merge-bot`。

---

## 超出 10 轮或结束时的汇报内容
1. **分支、提交与 MR**：分支名、提交 SHA、`ChangeLog.md` 摘要、MR 链接与编号。
2. **闭环执行明细**：总轮次、每轮修复的 CI 报错与审查问题、已排除的误报依据。
3. **最终结论**：合并成功；若超过 10 轮未收敛，列出当前失败 Job 链接/日志、残留 bot 评论及建议人工处理方向。
