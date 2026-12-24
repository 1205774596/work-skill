#!/usr/bin/env bash
set -euo pipefail

# 从环境变量读取 Jenkins 地址与认证信息（不要硬编码在脚本里）
JENKINS_URL="${JENKINS_URL:?ERROR: 缺少环境变量 JENKINS_URL}"
JENKINS_URL="${JENKINS_URL%/}"
ALLOWED_JOB="job/Tools/job/merge-mr"

JENKINS_USER="${JENKINS_USER:?ERROR: 缺少环境变量 JENKINS_USER}"
JENKINS_TOKEN="${JENKINS_TOKEN:?ERROR: 缺少环境变量 JENKINS_TOKEN}"

PROJECT_ID=""
MR_ID=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project-id) PROJECT_ID="${2:-}"; shift 2 ;;
    --mr-id)      MR_ID="${2:-}"; shift 2 ;;
    *) echo "ERROR: 不允许的参数 $1"; exit 1 ;;
  esac
done

# 强校验：防止传空值或注入非数字/非法字符
if [[ -z "$PROJECT_ID" || -z "$MR_ID" ]]; then
  echo "ERROR: 必须同时提供 --project-id 和 --mr-id"
  echo "用法: bash scripts/trigger_merge.sh --project-id <项目ID> --mr-id <MR_ID>"
  exit 1
fi

if ! [[ "$MR_ID" =~ ^[0-9]+$ ]]; then
  echo "ERROR: MR_ID 必须是纯数字，当前值: $MR_ID"
  exit 1
fi

# 触发带参数构建，同时捕获 HTTP 状态码和响应头（用于获取队列地址）
TMP_HEADERS=$(mktemp)
trap 'rm -f "$TMP_HEADERS"' EXIT

HTTP_CODE=$(curl -sS -o /dev/null -w "%{http_code}" -D "$TMP_HEADERS" \
  -X POST \
  -u "${JENKINS_USER}:${JENKINS_TOKEN}" \
  "${JENKINS_URL}/${ALLOWED_JOB}/buildWithParameters?delay=0sec" \
  --data-urlencode "PROJECT_ID=${PROJECT_ID}" \
  --data-urlencode "MR_ID=${MR_ID}")

if [[ "$HTTP_CODE" == "201" || "$HTTP_CODE" == "200" ]]; then
  QUEUE_URL=$(grep -i '^Location:' "$TMP_HEADERS" | awk '{print $2}' | tr -d '\r\n' || true)
  echo "OK: 已触发 Jenkins 合并任务 (PROJECT_ID=${PROJECT_ID}, MR_ID=${MR_ID})"
  echo "Job 地址: ${JENKINS_URL}/${ALLOWED_JOB}/"
  [[ -n "$QUEUE_URL" ]] && echo "队列地址: ${QUEUE_URL}"
else
  echo "ERROR: 触发失败，HTTP 状态码: ${HTTP_CODE}"
  exit 1
fi
