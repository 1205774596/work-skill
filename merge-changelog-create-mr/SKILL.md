---
name: merge-changelog-create-mr
description: "解决当前分支的 Git 合并/变基冲突、在 ChangeLog.md 的 [Unreleased] 补充变更说明、执行本地测试与 Lint 校验、提交推送并创建 GitLab MR，随后自动监听并循环修复 MR（CI 报错 + build-master-bot 审查）。当用户要求解决冲突、更新 changelog、提交推送、创建 MR 并监听该 MR 时使用。"
---

# 解决冲突、更新 ChangeLog、创建并监听 MR

自动化完成从冲突解决、变更记录整理、本地验证、提交推送、创建 Merge Request 到持续监听与修复（接入 `auto-fix-mr` 闭环）的全流程。

## 核心约束

1. **只提交作用域内的已跟踪/目标变更**：先看 `git status -s`，不要盲目 `git add -A` 把本地调试文件、未跟踪文档或临时产物带入提交。
2. **禁止覆盖用户未保存工作**：严禁对用户未改动提交的本地文件执行 `git reset --hard`、`git clean -fd` 或 `git checkout --`。
3. **冲突解决需兼顾语义完整**：不仅消除 `<<<<<<<` / `=======` / `>>>>>>>` 标记，还必须核对合入后跨文件契约（接口签名、配置校验、测试 mock、序列化结构、`ChangeLog.md` 去重）是否一致。
4. **先本地验证再提交推送**：推送前必须跑通格式检查、测试与 Lint。
5. **Windows PowerShell 语法兼容**：使用分号 `;` 衔接并检查 `$LASTEXITCODE`，避免使用 `&&` / `||`；从 User 级环境变量读取 `$env:GITLAB_URL` 与 `$env:GITLAB_TOKEN`。

## 执行步骤

### 1. 识别状态并解决冲突

1. 检查当前分支、合并/变基状态（`MERGE_HEAD` / `REBASE_HEAD`）和冲突清单：
   ```powershell
   git branch --show-current
   git status -s -uno
   ```
2. 逐个阅读冲突文件（以及与合并目标同改动的关联文件），确认两边的修改意图后完成合并解决，执行 `git add <resolved-files>` 标记已解决。
3. 解决冲突后，同时检查本次合入与本分支的**语义兼容性**（如目标分支新增的校验/字段是否要求更新本分支的单测或装配代码）。

### 2. 检查并更新 `ChangeLog.md`

1. 查看 `ChangeLog.md` 顶部 `## [Unreleased]` 小节及本分支相对目标分支（如 `origin/main`）的差异：
   ```powershell
   git diff origin/main --stat
   ```
2. 在 `## [Unreleased]` 下对应的 `### Added` / `### Changed` / `### Fixed` 中添加简洁明确的说明，概括本分支核心功能、数据库迁移或行为变化（若合并导致同一条目在 `[Unreleased]` 与已发布版本间重复，一并清理）。

### 3. 本地构建、测试与 Lint 校验

1. 对修改的 Go 文件执行 `gofmt -w`（如有其他语言按项目规范格式化）。
2. 运行全仓或受影响包测试与静态检查：
   ```powershell
   go test -count=1 ./...
   if ($LASTEXITCODE -eq 0) { go vet ./... }
   if ($LASTEXITCODE -eq 0) { golangci-lint run --new-from-rev=origin/main ./<changed-pkg>/... }
   ```
3. 确认全部通过、工作区无残留冲突标记后，才进入提交步骤。

### 4. 提交、推送并创建（或复用）GitLab MR

1. 读取用户环境变量中的 GitLab 凭据先查询是否已存在 `opened` 状态的 MR：
   ```powershell
   $env:GITLAB_URL = [Environment]::GetEnvironmentVariable("GITLAB_URL", "User")
   $env:GITLAB_TOKEN = [Environment]::GetEnvironmentVariable("GITLAB_TOKEN", "User")
   ```
   （若 `GITLAB_TOKEN` 为只读权限，调用 GitLab REST API `POST /merge_requests` 会返回 403；统一优先使用 `git push -o merge_request.create` 创建 MR，并用该只读 token 查询 MR 编号、流水线与评论。）
2. 若处于 `merge` 状态执行 `git commit --no-edit`（或自定义提交信息）完成合并提交；若处于 `rebase` 状态先设置 `$env:GIT_EDITOR = "true"` 并 `git rebase --continue`，之后如有新增修改（如 `ChangeLog.md`）按需 `git add` 与 `git commit`。
3. 推送当前分支并在没有开启 MR 时通过 push option 创建指向默认主分支（`main`）的 MR：
   ```powershell
   git push -u origin HEAD -o merge_request.create -o merge_request.target=main -o merge_request.title="<type>(<scope>): <concise summary>"
   ```
   - 如提交推送与创建 MR 分开进行且远端分支已是最新、钩子未触发创建，可执行 `git commit --amend --no-edit` 后再 `git push --force-with-lease -o merge_request.create -o merge_request.target=main -o merge_request.title="..."`（仅限尚未合并的个人特性分支）。
4. 使用 Python 读取创建/复用的 MR `iid`、`web_url`、`head_pipeline`，并记录 UTC 水位线时间 `SINCE`（格式 `yyyy-MM-ddTHH:mm:ssZ`）。

### 5. 监听 MR 并循环修复（最多 5 轮）

遵循 `auto-fix-mr` 规范执行闭环（`round = 1..5`）：

1. 后台运行轮询脚本等待流水线完成与机器人评论：
   ```powershell
   $env:GITLAB_URL = [Environment]::GetEnvironmentVariable("GITLAB_URL", "User")
   $env:GITLAB_TOKEN = [Environment]::GetEnvironmentVariable("GITLAB_TOKEN", "User")
   python scripts/poll_mr_bot.py --project-id "<project-id>" --mr-iid "<mr-iid>" --bot-user "build-master-bot" --since "<SINCE>" --timeout 600 --interval 20
   ```
2. 根据返回结果分类处理：
   - **CI 失败**：若日志显示 Runner/基础设施问题（如磁盘满 `no space left on device`、网络超时），暂停并提示人工重试；若是代码/格式/Lint/单测问题，纳入本轮修复。
   - **`build-master-bot` 评论**：逐条结合完整代码核实。真实有效问题纳入修复；确认不可能触发的误报/已覆盖场景记录排除依据；若涉及业务取舍或高风险改动则暂停确认。
   - **终止条件**：CI 成功且无未解决真实风险（无新风险评论或仅通过关键词）时结束并输出总结；达到 5 轮仍未收敛时停止，汇总前 5 轮修复、当前失败 Job 链接及残留意见。
3. 本轮修复完通过本地验证后，提交（`fix: resolve CI and review bot issues (round N/5)`）并推送，更新 `SINCE` 进入下一轮探测。

## 最终回复模板

完成后向用户简洁汇报：
- **分支与冲突解决**：说明冲突文件及解决策略。
- **ChangeLog 与提交**：给出 `ChangeLog.md` 补充内容摘要及提交 SHA。
- **MR 信息**：贴出可点击的 MR 链接（`web_url`）与编号。
- **监听与修复结论**：说明总轮次、每轮修复项（若有）、最终 CI 状态及 `build-master-bot` 结论。
