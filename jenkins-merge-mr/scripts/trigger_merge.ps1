param(
  [Parameter(Mandatory = $true)]
  [string]$ProjectId,

  [Parameter(Mandatory = $true)]
  [string]$MrId
)

$ErrorActionPreference = 'Stop'

# 从进程或用户环境变量读取 Jenkins 地址与认证信息（绝不硬编码）
$JenkinsUrl = if ($env:JENKINS_URL) { $env:JENKINS_URL } else { [Environment]::GetEnvironmentVariable('JENKINS_URL', 'User') }
$JenkinsUser = if ($env:JENKINS_USER) { $env:JENKINS_USER } else { [Environment]::GetEnvironmentVariable('JENKINS_USER', 'User') }
$JenkinsToken = if ($env:JENKINS_TOKEN) { $env:JENKINS_TOKEN } else { [Environment]::GetEnvironmentVariable('JENKINS_TOKEN', 'User') }
$AllowedJob = 'job/Tools/job/merge-mr'

if ([string]::IsNullOrWhiteSpace($JenkinsUrl)) {
  Write-Error 'ERROR: 缺少环境变量 JENKINS_URL'
  exit 1
}
$JenkinsUrl = $JenkinsUrl.TrimEnd('/')

if ([string]::IsNullOrWhiteSpace($JenkinsUser)) {
  Write-Error 'ERROR: 缺少环境变量 JENKINS_USER'
  exit 1
}
if ([string]::IsNullOrWhiteSpace($JenkinsToken)) {
  Write-Error 'ERROR: 缺少环境变量 JENKINS_TOKEN'
  exit 1
}

if ([string]::IsNullOrWhiteSpace($ProjectId) -or [string]::IsNullOrWhiteSpace($MrId)) {
  Write-Error 'ERROR: 必须同时提供 -ProjectId 和 -MrId'
  exit 1
}
if ($MrId -notmatch '^[0-9]+$') {
  Write-Error "ERROR: MR_ID 必须是纯数字，当前值: $MrId"
  exit 1
}

$TmpHeaders = [System.IO.Path]::GetTempFileName()
try {
  $HttpCode = & curl.exe -sS -o NUL -w "%{http_code}" -D $TmpHeaders `
    -X POST `
    -u "${JenkinsUser}:${JenkinsToken}" `
    "${JenkinsUrl}/${AllowedJob}/buildWithParameters?delay=0sec" `
    --data-urlencode "PROJECT_ID=${ProjectId}" `
    --data-urlencode "MR_ID=${MrId}"

  if ($HttpCode -eq '201' -or $HttpCode -eq '200') {
    $QueueLine = Get-Content $TmpHeaders | Where-Object { $_ -match '(?i)^Location:' } | Select-Object -First 1
    $QueueUrl = if ($QueueLine) { ($QueueLine -replace '(?i)^Location:\s*', '').Trim() } else { '' }
    Write-Output "OK: 已触发 Jenkins 合并任务 (PROJECT_ID=${ProjectId}, MR_ID=${MrId})"
    Write-Output "Job 地址: ${JenkinsUrl}/${AllowedJob}/"
    if ($QueueUrl) {
      Write-Output "队列地址: ${QueueUrl}"
    }
  } else {
    Write-Error "ERROR: 触发失败，HTTP 状态码: ${HttpCode}"
    exit 1
  }
} finally {
  Remove-Item -Force -ErrorAction SilentlyContinue $TmpHeaders
}
