---
name: mr-delivery
description: "前端专用 MR 交付：先将 main 代码合并到当前 MR 分支、更新 ChangeLog.md、执行前端构建与校验、提交推送并创建 GitLab MR，使用渐进轮询脚本（10s→20s→30s）监听 CI；CI 失败自动根据最后 50 行报错修复，CI 通过后触发 Jenkins 合并，并继续渐进轮询 MR 评论（merge-bot），若无需修改则自动回复并再次触发 Jenkins 合并，若需修改则修复后重走流程。整个循环最多 10 次。"
---

# 前端专用 MR 交付（ChangeLog + CI 监听修复 + Jenkins 合并闭环）

本技能专为前端仓库（如 Vue / TypeScript 项目）设计，将 `origin/main` 同步、`ChangeLog.md` 更新、前端本地验证、代码提交推送、CI 监听修复、Jenkins 自动合并以及合并后 `merge-bot` 评论处理串联为完整闭环。

## 核心约束

1. **最大循环上限：`MAX_ROUNDS = 10`**。维护从 `1` 开始的计数器 `round`（每次 CI 修复重推、不改代码回复后重合并、或根据 bot 评论修改重推均计为 1 轮）。一旦 `round > 10`，**必须立即停止**，汇总当前状态与残留问题交由人工处理。
2. **只提交作用域内的改动**：先检查 `git status -s --untracked-files=no`，按明确文件路径 `git add`，严禁盲目 `git add -A`。
3. **推送前本地验证**：每次提交推送前必须跑通本地测试与代码检查，确认通过后才允许 `git push`。
4. **安全与凭据**：严禁在日志、提交信息、回复内容中打印 `GITLAB_TOKEN`、`JENKINS_USER`、`JENKINS_TOKEN`。脚本会自动读取环境变量（Windows 下支持自动回退读取 User 级环境变量）。
5. **Windows PowerShell 5.1 兼容**：命令间用 `;` 分隔并检查 `$LASTEXITCODE`，不要使用 `&&` / `||`。

---

## 关联脚本路径

- **监听 MR CI 脚本**（`10s -> 20s -> 30s`，失败返回最后 50 行日志）：
  `scripts/poll_mr_ci.py`
- **监听 MR 评论与合并状态脚本**（`10s -> 20s -> 30s`）：
  `scripts/poll_mr_comments.py`
- **自动回复 MR 评论脚本**：
  `scripts/reply_mr_comment.py`
- **Jenkins 合并脚本**（复用 `jenkins-merge-mr` 技能）：
  `../jenkins-merge-mr/scripts/trigger_merge.ps1`

---

## 执行流程

### 第 1 步：合并 `main` 到当前分支并更新 `ChangeLog.md`

1. **在编写 `ChangeLog.md` 之前，必须先拉取并将最新 `main`（`origin/main`）合并到当前需要提交 MR 的分支上**：
   ```powershell
   git branch --show-current
   git status -s --untracked-files=no
   git fetch origin main
   git merge origin/main
   ```
   - 若存在未暂存改动导致无法直接合并，先妥善处理或暂存后再合并，严禁使用 `git reset --hard` 丢弃改动。
   - 若合并过程中出现冲突（包括 `ChangeLog.md` 冲突），先解决全部冲突并完成合并提交。
2. 合并 `main` 完成后，读取 `ChangeLog.md` 的 `## [Unreleased]` 区块及当前分支相对 `origin/main` 的变动摘要（`git diff --stat origin/main...HEAD`），在对应分类（`### Added` / `### Changed` / `### Fixed`）下补充清晰简洁的变更说明，确保同类三级标题不重复。

### 第 2 步：前端本地校验与推送创建 MR

1. 对修改文件执行前端本地类型检查、Lint、单测与构建（按仓库 `package.json` 脚本执行，例如 `npm run typecheck` / `npm run lint` / `npm run build` / `npm test`）。
2. 按明确路径暂存并提交：
   ```powershell
   git add <scoped-files>
   git commit -m "<type>(<scope>): <concise summary>"
   ```
3. 推送并创建（或复用）指向 `main` 的 MR：
   ```powershell
   git push -u origin HEAD -o merge_request.create -o merge_request.target=main -o "merge_request.title=<type>(<scope>): <concise summary>"
   ```
4. 确认目标项目的 GitLab `PROJECT_ID`（如 `your-group/your-project`）、Jenkins 数字项目 ID（如 `1001`）以及 `MR_IID`。

---

### 第 3 步：进入闭环（`round = 1`，最多 10 轮）

当 `round <= 10` 时，依次执行：

#### 3.1 监听 MR CI 状态

运行 CI 监听脚本（第 1 次 10s，第 2 次 20s，之后 30s）：
```powershell
python "<skill-dir>/scripts/poll_mr_ci.py" --project-id "<GITLAB_PROJECT_ID>" --mr-iid "<MR_IID>" --tail-lines 50 --timeout 900
```

- **若返回 `status == "error"` 或 `"timeout"`**：立即停止并向用户报告原因。
- **若返回 `status == "failed"`**：
  - 检查 `failed_jobs[].log_tail`（最后 50 行报错）与 `failure_reason`。
  - 若属于 Runner 超时、网络抖动、镜像拉取失败等基础设施故障：停止并提示人工重试 CI。
  - 若属于代码、测试、格式或 Lint 问题：根据报错修复代码 -> 运行本地测试确认通过 -> `git add <files>; git commit -m "fix: resolve CI failure (round $round/10)"; git push` -> 令 `round = round + 1`，**回到 3.1 继续监听 CI**。
- **若返回 `status == "passed"`**：进入 3.2。

#### 3.2 触发 Jenkins 合并代码

1. 记录触发前的水位线时间戳 `SINCE`（UTC ISO8601）：
   ```powershell
   $since = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")
   ```
2. 触发 Jenkins 合并任务：
   ```powershell
   powershell -ExecutionPolicy Bypass -File "<jenkins-merge-mr-dir>/scripts/trigger_merge.ps1" -ProjectId <JENKINS_PROJECT_ID> -MrId <MR_IID>
   ```
   - 若 Jenkins 触发失败（非 `200`/`201`），立即报错停止并反馈 HTTP 状态码。

#### 3.3 监听 MR 评论与合并结果

Jenkins 触发完成后，运行评论监听脚本（第 1 次 10s，第 2 次 20s，之后 30s）：
```powershell
python "<skill-dir>/scripts/poll_mr_comments.py" --project-id "<GITLAB_PROJECT_ID>" --mr-iid "<MR_IID>" --bot-user "merge-bot" --since "$since" --timeout 600
```

根据脚本返回值处理：
- **情况 A：`status == "merged"`**
  - 代码已成功合并！退出循环，向用户总结汇报。
- **情况 B：`status == "closed"` / `"error"` / `"timeout"`**
  - 停止循环，向用户汇报当前 MR 状态与最后记录的评论。
- **情况 C：`status == "comment_received"`（`merge-bot` 评论不能合并）**
  - 逐条阅读 `comments[].body`（以及 `file`、`line`、`discussion_id`），结合完整代码上下文判断**是否需要修改代码**：
    1. **不需要修改**（例如误报、不可能复现的边界、已确认的业务设计或无需代码改动即可合并）：
       - 调用自动回复脚本向该 `discussion_id`（若无则发在 MR 下）说明无需修改的依据：
         ```powershell
         python "<skill-dir>/scripts/reply_mr_comment.py" --project-id "<GITLAB_PROJECT_ID>" --mr-iid "<MR_IID>" --discussion-id "<DISCUSSION_ID>" --body "<说明无需修改的原因>"
         ```
       - 令 `round = round + 1`（若 `round > 10` 则停止汇报），**回到 3.2 再次触发 Jenkins 合并并继续监听评论**。
    2. **确认需要修改**：
       - 修复代码并运行本地测试验证通过。
       - 提交并推送修复：`git add <files>; git commit -m "fix: address merge-bot review (round $round/10)"; git push`。
       - 令 `round = round + 1`（若 `round > 10` 则停止汇报），**回到 3.1 重新监听 CI -> Jenkins 合并 -> 监听评论**。

---

## 超出 10 轮时的兜底处理

若 `round > 10` 仍未完成合并，立即停止并向用户汇总：
1. 前 10 轮每轮的执行动作（CI 修复、自动回复、Jenkins 重试）。
2. 当前最新的 CI 状态或 `merge-bot` 阻止合并的具体评论内容。
3. 建议人工介入处理的方向。
