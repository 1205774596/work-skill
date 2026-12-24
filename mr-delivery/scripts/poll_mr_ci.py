#!/usr/bin/env python3
"""Poll GitLab MR CI pipeline status with progressive intervals (10s, 20s, then 30s)."""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ANSI_ESCAPE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
RUNNING_STATUSES = {
    "created",
    "waiting_for_resource",
    "preparing",
    "pending",
    "running",
    "scheduled",
    "manual",
}


def get_env_with_user_fallback(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if value or sys.platform != "win32":
        return value
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            reg_val, _ = winreg.QueryValueEx(key, name)
            return str(reg_val).strip()
    except OSError:
        return ""


def api_get(gitlab_url: str, token: str, path: str, is_json: bool = True):
    url = f"{gitlab_url.rstrip('/')}{path}"
    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if is_json else raw


def interval_for_attempt(attempt: int) -> int:
    if attempt == 0:
        return 10
    if attempt == 1:
        return 20
    return 30


def fetch_failed_jobs(
    gitlab_url: str, token: str, encoded_pid: str, pipeline_id: int, tail_lines: int
) -> list:
    jobs = api_get(
        gitlab_url,
        token,
        f"/api/v4/projects/{encoded_pid}/pipelines/{pipeline_id}/jobs?scope[]=failed&per_page=20",
    )
    failed_jobs = []
    for job in jobs:
        job_id = job["id"]
        trace = api_get(
            gitlab_url,
            token,
            f"/api/v4/projects/{encoded_pid}/jobs/{job_id}/trace",
            is_json=False,
        )
        clean_trace = ANSI_ESCAPE.sub("", trace)
        lines = clean_trace.splitlines()
        failed_jobs.append(
            {
                "job_id": job_id,
                "name": job.get("name"),
                "stage": job.get("stage"),
                "web_url": job.get("web_url"),
                "failure_reason": job.get("failure_reason"),
                "log_tail": "\n".join(lines[-tail_lines:]),
            }
        )
    return failed_jobs


def check_latest_pipeline(
    gitlab_url: str, token: str, encoded_pid: str, mr_iid: str, tail_lines: int
) -> dict:
    pipelines = api_get(
        gitlab_url,
        token,
        f"/api/v4/projects/{encoded_pid}/merge_requests/{mr_iid}/pipelines?per_page=1",
    )
    if not pipelines:
        return {"status": "none", "pipeline_id": None, "web_url": None, "failed_jobs": []}

    latest = pipelines[0]
    ci_status = latest.get("status", "unknown")
    pipeline_id = latest.get("id")
    web_url = latest.get("web_url")

    if ci_status == "success":
        return {
            "status": "passed",
            "ci_status": ci_status,
            "pipeline_id": pipeline_id,
            "web_url": web_url,
            "failed_jobs": [],
        }

    if ci_status in RUNNING_STATUSES:
        return {
            "status": "running",
            "ci_status": ci_status,
            "pipeline_id": pipeline_id,
            "web_url": web_url,
            "failed_jobs": [],
        }

    failed_jobs = []
    if pipeline_id is not None:
        failed_jobs = fetch_failed_jobs(gitlab_url, token, encoded_pid, pipeline_id, tail_lines)

    return {
        "status": "failed",
        "ci_status": ci_status,
        "pipeline_id": pipeline_id,
        "web_url": web_url,
        "failed_jobs": failed_jobs,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Poll GitLab MR CI status (10s -> 20s -> 30s) until completion."
    )
    parser.add_argument("--project-id", required=True, help="GitLab Project ID or path")
    parser.add_argument("--mr-iid", required=True, help="MR IID")
    parser.add_argument("--tail-lines", type=int, default=50, help="Failed log tail lines (default: 50)")
    parser.add_argument("--timeout", type=int, default=900, help="Max wait seconds (default: 900)")
    args = parser.parse_args()

    gitlab_url = get_env_with_user_fallback("GITLAB_URL")
    token = get_env_with_user_fallback("GITLAB_TOKEN")
    if not gitlab_url or not token:
        print(json.dumps({"status": "error", "message": "Missing GITLAB_URL or GITLAB_TOKEN"}, ensure_ascii=False))
        sys.exit(1)

    encoded_pid = urllib.parse.quote(args.project_id, safe="")
    deadline = time.time() + args.timeout
    attempt = 0
    last_result = {"status": "unknown", "pipeline_id": None, "failed_jobs": []}

    while time.time() < deadline:
        try:
            last_result = check_latest_pipeline(
                gitlab_url, token, encoded_pid, args.mr_iid, args.tail_lines
            )
            if last_result["status"] in ("passed", "failed"):
                print(json.dumps(last_result, ensure_ascii=False, indent=2))
                sys.exit(0)
        except Exception as exc:
            print(f"[warn] poll CI failed: {exc}", file=sys.stderr)

        sleep_sec = interval_for_attempt(attempt)
        attempt += 1
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        time.sleep(min(sleep_sec, remaining))

    print(
        json.dumps(
            {
                "status": "timeout",
                "message": f"CI did not finish within {args.timeout}s",
                "last": last_result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
