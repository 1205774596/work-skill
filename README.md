# work-skill

personal skill for better work

## Skills

| 目录 | 技能 | 说明 |
|---|---|---|
| [tech-design-doc](./tech-design-doc/SKILL.md) | 技术设计方案 | 以精炼、高信息密度的工程风格撰写技术设计方案（Tech Design Doc），触发于「写技术方案」「技术设计文档」「系统设计」等。 |
| [split-go-mr](./split-go-mr/SKILL.md) | Go MR 拆分 | 将大型 Go 改动拆成多个领域隔离、可评审的小 MR：每个 MR 独立分支、非测试代码不超过 300 行、每步保证 `go build` / `go test` 通过。触发于「拆分 MR」「MR 超过 300 行」等。 |
| [split-vue-mr](./split-vue-mr/SKILL.md) | Vue MR 拆分 | 将大型 Vue/TypeScript 前端改动按最小可编译闭包拆成多个独立分支的 MR，每个 MR 新增行严格小于 300。触发于「拆分 MR」「分批提交」「split vue MR」等。 |
| [dev-work-report](./dev-work-report/SKILL.md) | 研发日报/周报 | 将零散的 git log、提交记录、接口文档或工作流水账提炼为交付导向的工作汇报，过滤 MR 合并、代码字段等过程噪音。触发于「总结今日工作」「整理周报」「写工作汇报」等。 |
| [auto-fix-mr](./auto-fix-mr/SKILL.md) | MR 自动修复闭环 | 自动探测 GitLab MR 的 CI 报错与审查机器人评论并循环修复（最多 5 轮），排除误报、基础设施故障后本地验证并提交推送。 |
| [changelog-commit-create-mr](./changelog-commit-create-mr/SKILL.md) | 更新 ChangeLog 并创建监听 MR | 同步 `origin/main`、在 `ChangeLog.md` 的 `[Unreleased]` 补充变更说明、执行本地测试与 Lint、提交推送创建 GitLab MR 并接入 `auto-fix-mr` 闭环。 |
| [merge-changelog-create-mr](./merge-changelog-create-mr/SKILL.md) | 解决冲突并创建监听 MR | 解决当前分支 Git 合并/变基冲突、更新 `ChangeLog.md`、本地校验、提交推送创建 GitLab MR，并自动监听循环修复。 |
| [jenkins-merge-mr](./jenkins-merge-mr/SKILL.md) | Jenkins 触发 MR 合并 | 通过环境变量配置的 Jenkins Job（`job/Tools/job/merge-mr`）触发 GitLab MR 自动合并任务，提供 PowerShell 与 Bash 脚本。 |
| [mr-delivery](./mr-delivery/SKILL.md) | 前端专用 MR 交付闭环 | 专为前端（Vue / TypeScript）仓库设计：合并 `main` 并更新 `ChangeLog.md`、前端本地校验、创建 MR、渐进轮询（10s→20s→30s）监听 CI 与 `merge-bot` 评论并触发 Jenkins 合并（最多 10 轮）。 |
| [backend-mr-delivery](./backend-mr-delivery/SKILL.md) | 后端专用 MR 交付闭环 | 专为后端（Go）仓库设计：合并 `main` 并更新 `ChangeLog.md`、Go 测试与 Lint 校验、联合监听 CI 与 `build-master-bot`、触发 Jenkins 合并并轮询 `merge-bot` 评论（最多 10 轮）。 |
| [sync-stacked-mr](./sync-stacked-mr/SKILL.md) | 堆叠 MR 分支同步 | 提交推送堆叠分支链（如 `mr/01 -> mr/02 -> ...`）中已修复的当前 MR 分支，并依次 `rebase --onto` 同步所有下游分支（支持 worktree 感知与冲突处理）。 |
