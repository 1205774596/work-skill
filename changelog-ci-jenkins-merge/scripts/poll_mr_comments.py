#!/usr/bin/env python3
"""Poll GitLab MR merge status and merge-bot comments with progressive intervals (10s, 20s, then 30s)."""

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime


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


def parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def api_get(gitlab_url: str, token: str, path: str):
    url = f"{gitlab_url.rstrip('/')}{path}"
    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def interval_for_attempt(attempt: int) -> int:
    if attempt == 0:
        return 10
    if attempt == 1:
        return 20
    return 30


def collect_bot_comments(discussions: list, bot_users: set, since_dt: datetime) -> list:
    results = []
    for disc in discussions:
        for note in disc.get("notes", []):
            if note.get("system"):
                continue
            author = note.get("author", {}).get("username", "")
            if bot_users and author not in bot_users:
                continue
            if note.get("resolvable") and note.get("resolved"):
                continue
            if parse_iso(note["created_at"]) <= since_dt:
                continue

            pos = note.get("position") or {}
            results.append(
                {
                    "discussion_id": disc.get("id"),
                    "note_id": note.get("id"),
                    "author": author,
                    "created_at": note["created_at"],
                    "file": pos.get("new_path") or pos.get("old_path"),
                    "line": pos.get("new_line") or pos.get("old_line"),
                    "body": note.get("body", "").strip(),
                }
            )
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Poll GitLab MR merge state and bot comments (10s -> 20s -> 30s)."
    )
    parser.add_argument("--project-id", required=True, help="GitLab Project ID or path")
    parser.add_argument("--mr-iid", required=True, help="MR IID")
    parser.add_argument(
        "--bot-user",
        default="merge-bot",
        help="Comma-separated bot usernames to watch (default: merge-bot)",
    )
    parser.add_argument("--since", required=True, help="UTC ISO8601 timestamp watermark")
    parser.add_argument("--timeout", type=int, default=600, help="Max wait seconds (default: 600)")
    args = parser.parse_args()

    gitlab_url = get_env_with_user_fallback("GITLAB_URL")
    token = get_env_with_user_fallback("GITLAB_TOKEN")
    if not gitlab_url or not token:
        print(json.dumps({"status": "error", "message": "Missing GITLAB_URL or GITLAB_TOKEN"}, ensure_ascii=False))
        sys.exit(1)

    encoded_pid = urllib.parse.quote(args.project_id, safe="")
    bot_users = {u.strip() for u in args.bot_user.split(",") if u.strip()}
    since_dt = parse_iso(args.since)
    deadline = time.time() + args.timeout
    attempt = 0

    last_mr_state = "unknown"
    last_comments = []

    while time.time() < deadline:
        try:
            mr = api_get(
                gitlab_url,
                token,
                f"/api/v4/projects/{encoded_pid}/merge_requests/{args.mr_iid}",
            )
            last_mr_state = mr.get("state", "unknown")
            if last_mr_state == "merged":
                print(
                    json.dumps(
                        {
                            "status": "merged",
                            "mr_state": last_mr_state,
                            "web_url": mr.get("web_url"),
                            "merged_at": mr.get("merged_at"),
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                sys.exit(0)

            if last_mr_state == "closed":
                print(
                    json.dumps(
                        {
                            "status": "closed",
                            "mr_state": last_mr_state,
                            "web_url": mr.get("web_url"),
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                sys.exit(0)

            discussions = api_get(
                gitlab_url,
                token,
                f"/api/v4/projects/{encoded_pid}/merge_requests/{args.mr_iid}/discussions?per_page=100",
            )
            last_comments = collect_bot_comments(discussions, bot_users, since_dt)
            if last_comments:
                print(
                    json.dumps(
                        {
                            "status": "comment_received",
                            "mr_state": last_mr_state,
                            "merge_status": mr.get("merge_status"),
                            "detailed_merge_status": mr.get("detailed_merge_status"),
                            "comments": last_comments,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                sys.exit(0)
        except Exception as exc:
            print(f"[warn] poll MR comments failed: {exc}", file=sys.stderr)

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
                "mr_state": last_mr_state,
                "comments": last_comments,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
