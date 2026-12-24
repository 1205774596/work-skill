#!/usr/bin/env python3
"""Post a reply comment to a GitLab MR or a specific discussion thread."""

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request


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


def api_post(gitlab_url: str, token: str, path: str, payload: dict) -> dict:
    url = f"{gitlab_url.rstrip('/')}{path}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "PRIVATE-TOKEN": token,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description="Reply to a GitLab MR or discussion thread.")
    parser.add_argument("--project-id", required=True, help="GitLab Project ID or path")
    parser.add_argument("--mr-iid", required=True, help="MR IID")
    parser.add_argument("--discussion-id", default="", help="Optional discussion ID to reply in thread")
    parser.add_argument("--body", required=True, help="Reply comment body")
    args = parser.parse_args()

    gitlab_url = get_env_with_user_fallback("GITLAB_URL")
    token = get_env_with_user_fallback("GITLAB_TOKEN")
    if not gitlab_url or not token:
        print(json.dumps({"status": "error", "message": "Missing GITLAB_URL or GITLAB_TOKEN"}, ensure_ascii=False))
        sys.exit(1)

    encoded_pid = urllib.parse.quote(args.project_id, safe="")
    if args.discussion_id:
        path = (
            f"/api/v4/projects/{encoded_pid}/merge_requests/{args.mr_iid}"
            f"/discussions/{args.discussion_id}/notes"
        )
    else:
        path = f"/api/v4/projects/{encoded_pid}/merge_requests/{args.mr_iid}/notes"

    try:
        created = api_post(gitlab_url, token, path, {"body": args.body})
        print(
            json.dumps(
                {
                    "status": "replied",
                    "note_id": created.get("id"),
                    "discussion_id": args.discussion_id or None,
                    "created_at": created.get("created_at"),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    except Exception as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
