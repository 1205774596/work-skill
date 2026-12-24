---
name: changelog-commit-create-mr
description: "同步目标分支（如 origin/main）、在 ChangeLog.md 的 [Unreleased] 补充变更说明、执行本地测试与 Lint 校验、提交推送并创建 GitLab MR，随后自动监听并循环修复 MR（CI 报错 + build-master-bot 审查，最多 5 轮）。当用户要求“更新 ChangeLog.md、提交推送并创建 MR 监听”时使用。"
---

# 更新 ChangeLog、提交推送、创建并监听 MR

自动化完成从检查目标分支同步、补充 `ChangeLog.md`、本地验证、提交推送、创建 Merge Request 到持续监听与修复（接入 `auto-fix-mr` 闭环）的全流程。

## 核心约束

1. **只提交作用域内的目标变更**：先看 `git status -s --untracked-files=no`，按明确文件路径 `git add`，严禁盲目 `git add -A` 把无关未跟踪文件或本地调试产物带入提交。
2. **禁止覆盖用户未保存工作**：严禁执行 `git reset --hard`、`git clean -fd` 或对用户改动文件执行 `git checkout --`。
3. **推送前确保同步目标分支且无格式/Lint 隐患**：
   - 先 `git fetch origin main`，若目标分支领先当前分支，先合入最新 `origin/main`（避免分支落后导致门禁检查失败）。
   - 确保 `ChangeLog.md` 的 `## [Unreleased]` 下同类三级标题（`### Added` / `### Changed` / `### Fixed`）不重复。
   - 修改 Go 代码时仅对变动文件执行 `gofmt -w`，跑通测试与 `golangci-lint`（含 `unused`、`ireturn`、`nestif`、`dupl` 等 CI 规则）。
4. **Windows PowerShell 5.1 语法兼容**：命令间用 `;` 分隔并检查 `$LASTEXITCODE`，不要使用 `&&` / `||`；从 User 级环境变量加载 `$env:GITLAB_URL` 与 `$env:GITLAB_TOKEN`。

## 执行步骤

### 1. 检查分支与同步目标分支

1. 查看当前分支与变更状态，拉取最新 `origin/main`：
   ```powershell
   git branch --show-current
   git status -s --untracked-files=no
   git fetch origin main
   git log --oneline HEAD..origin/main
   ```
2. 若当前分支已落后于 `origin/main`，合入 `origin/main` 并解决可能出现的冲突（尤其是 `ChangeLog.md`）。

### 2. 更新 `ChangeLog.md`

1. 读取 `ChangeLog.md` 顶部 `## [Unreleased]` 区块及当前分支变动摘要（`git diff --stat`）。
2. 在 `## [Unreleased]` 下已有的对应分类（`### Added` / `### Changed` / `### Fixed`）顶部补充清晰简洁的变更说明，确认不存在重复的三级标题。

### 3. 本地测试与 Lint 校验

1. 对修改的 Go 文件执行 `gofmt -w <changed-go-files>`。
2. 运行全仓测试、`go vet` 与增量 `golangci-lint`：
   ```powershell
   go test -count=1 ./...
   if ($LASTEXITCODE -eq 0) { go vet ./... }
   if ($LASTEXITCODE -eq 0) { golangci-lint run --new-from-rev=origin/main ./<changed-pkg>/... }
   if ($LASTEXITCODE -eq 0) { golangci-lint run --new-from-rev=origin/main --enable=unused,ineffassign,wastedassign,ireturn,nestif,dupl ./<changed-pkg>/... }
   ```
3. 全部通过后方可进入提交与推送。

### 4. 提交、推送并创建（或复用）GitLab MR

1. 按明确路径暂存目标改动（含 `ChangeLog.md`）并提交：
   ```powershell
   git add <scoped-files>
   git commit -m "<type>(<scope>): <concise summary>"
   ```
2. 记录 UTC 水位线 `SINCE`（格式 `yyyy-MM-ddTHH:mm:ssZ`），检查远端是否已有 `opened` MR；无则通过 push option 推送并创建指向 `main` 的 MR（适配只读 `GITLAB_TOKEN`）：
   ```powershell
   $since = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")
   git push -u origin HEAD -o merge_request.create -o merge_request.target=main -o "merge_request.title=<type>(<scope>): <concise summary>"
   ```
   - 若远端分支已是最新导致 push option 未触发创建，仅对尚未合并的个人特性分支执行 `git commit --amend --no-edit` 后 `git push --force-with-lease -o merge_request.create ...`。
3. 读取创建/复用的 MR `iid` 与 `web_url`：
   ```powershell
   $env:GITLAB_URL = [Environment]::GetEnvironmentVariable("GITLAB_URL", "User")
   $env:GITLAB_TOKEN = [Environment]::GetEnvironmentVariable("GITLAB_TOKEN", "User")
   ```

### 5. 监听 MR 并循环修复（最多 5 轮）

遵循 `auto-fix-mr` 规范执行闭环（`round = 1..5`）：

1. 后台运行轮询脚本等待流水线与机器人评论：
   ```powershell
   $env:GITLAB_URL = [Environment]::GetEnvironmentVariable("GITLAB_URL", "User")
   $env:GITLAB_TOKEN = [Environment]::GetEnvironmentVariable("GITLAB_TOKEN", "User")
   python scripts/poll_mr_bot.py --project-id "<project-id>" --mr-iid "<mr-iid>" --bot-user "build-master-bot" --since "<SINCE>" --timeout 600 --interval 20
   ```
2. 根据返回结果处理：
   - **CI 失败**：若为 Runner/基础设施故障，暂停并提示人工重试；若为代码/测试/Lint/分支同步问题，一次性修复并本地验证通过后提交推送（`fix: resolve CI and review bot issues (round N/5)`），更新 `SINCE` 进入下一轮。
   - **`build-master-bot` 评论**：结合完整代码逐条核实。真实有效问题纳入修复；确认不可能触发的误报或已明确确认的业务设计记录依据，不迎合做无意义改动；涉及核心业务取舍或高风险改动时暂停向用户确认。
   - **退出条件**：CI 通过且无未解决真实风险时结束并总结；达到 5 轮上限仍未收敛时停止并汇报剩余问题。

## 最终回复模板

完成后向用户简洁汇报：
- **分支与提交**：分支名、提交 SHA 与 `ChangeLog.md` 变更摘要。
- **MR 信息**：可点击的 MR 链接（`web_url`）与编号。
- **监听与修复结论**：总轮次、每轮修复项（若有）、最终 CI 状态及 `build-master-bot` 核实结论。
