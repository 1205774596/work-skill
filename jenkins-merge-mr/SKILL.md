---
name: jenkins-merge-mr
description: 通过 Jenkins (job/Tools/job/merge-mr) 触发 GitLab Merge Request 自动合并任务。适用于用户要求"用 Jenkins 合并 MR"、"触发合并任务"、"合入 MR"等场景。
---

# Jenkins Merge MR

通过 Jenkins Job（`<JENKINS_URL>/job/Tools/job/merge-mr`）触发指定 GitLab 仓库的 MR 合并任务。

## 凭据与安全约束

- **禁止**在任何文件、命令日志或回复中明文写入或打印 Jenkins 地址、用户名与 API Token。
- 配置与认证信息仅从环境变量读取：
  - `JENKINS_URL`（例如 `https://jenkins.example.com`）
  - `JENKINS_USER`
  - `JENKINS_TOKEN`
- 执行前若当前 shell 会话尚未加载用户级环境变量，PowerShell 脚本会自动回退读取 `[Environment]::GetEnvironmentVariable(..., 'User')`。

## 参数说明

- `PROJECT_ID`：目标仓库在 Jenkins 参数中对应的项目 ID 或路径（例如 `1001`）。
- `MR_ID`：必须为纯数字（例如 `123`）。

## 执行方式

> **注意**：仅在用户明确要求触发合并时才执行脚本；触发前先确认目标 `PROJECT_ID` 与 `MR_ID`。

### Windows PowerShell（推荐）

```powershell
powershell -ExecutionPolicy Bypass -File "scripts/trigger_merge.ps1" -ProjectId <PROJECT_ID> -MrId <MR_ID>
```

### Bash（Git Bash / Linux / macOS）

```bash
bash "scripts/trigger_merge.sh" --project-id <PROJECT_ID> --mr-id <MR_ID>
```

## 结果处理

- HTTP `200` / `201`：输出已触发的 `PROJECT_ID`、`MR_ID`、Job 地址与队列地址（`Location` 响应头）。
- 其他状态码或缺少环境变量：立即报错退出，向用户反馈 HTTP 状态码或缺失项。
