#!/usr/bin/env python3
"""Auto-update ZarXD/ZarXD README.md with latest blog posts and GitHub activity."""

from __future__ import annotations

import email.utils
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

USERNAME = "ZarXD"
RSS_URL = "https://heyiza.xyz/rss.xml"
README_PATH = "README.md"
IGNORED_REPOS = {
    f"{USERNAME}/{USERNAME}",
    f"{USERNAME}/gh-achievements-sandbox",
}
WIB = timezone(timedelta(hours=7))


def fetch_url(url: str, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {"User-Agent": f"{USERNAME}-profile-updater"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def fetch_blog_posts(limit: int = 5) -> str:
    try:
        raw = fetch_url(RSS_URL)
        root = ET.fromstring(raw)
        items = root.findall("./channel/item")
        lines: list[str] = []
        for item in items[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            date_str = ""
            if pub_raw:
                try:
                    dt = email.utils.parsedate_to_datetime(pub_raw)
                    date_str = dt.strftime("%b %d, %Y")
                except Exception:
                    date_str = ""
            if title and link:
                prefix = f"`{date_str}` — " if date_str else ""
                lines.append(f"- {prefix}[{title}]({link})")
        return "\n".join(lines) if lines else "- No posts found yet."
    except Exception as exc:
        print(f"Warning: failed to fetch RSS: {exc}")
        return "- Visit [heyiza.xyz/blog](https://heyiza.xyz/blog) for latest notes."


def format_event(ev: dict) -> tuple[str, str] | None:
    repo = ev.get("repo", {}).get("name", "")
    if not repo or repo in IGNORED_REPOS:
        return None

    ev_type = ev.get("type", "")
    payload = ev.get("payload", {})
    repo_url = f"https://github.com/{repo}"
    short_repo = repo.split("/", 1)[1] if repo.startswith(f"{USERNAME}/") else repo
    repo_md = f"[`{short_repo}`]({repo_url})"

    created_raw = ev.get("created_at", "")
    date_str = ""
    if created_raw:
        try:
            dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00")).astimezone(WIB)
            date_str = dt.strftime("%b %d")
        except Exception:
            pass
    date_prefix = f"`{date_str}` — " if date_str else ""

    if ev_type == "PushEvent":
        commits = payload.get("commits") or []
        size = payload.get("size") or len(commits)
        branch = (payload.get("ref") or "").replace("refs/heads/", "")
        if size > 0:
            noun = "commit" if size == 1 else "commits"
            return (f"push:{repo}", f"- {date_prefix}Pushed {size} {noun} to {repo_md}" + (f" (`{branch}`)" if branch else ""))
        return (f"push:{repo}", f"- {date_prefix}Pushed updates to {repo_md}")

    if ev_type == "PullRequestEvent":
        action = payload.get("action", "")
        pr = payload.get("pull_request", {})
        pr_num = pr.get("number")
        pr_title = pr.get("title", "")
        pr_url = pr.get("html_url", repo_url)
        if action == "closed" and pr.get("merged"):
            action = "Merged"
        elif action in ("opened", "reopened"):
            action = action.capitalize()
        else:
            return None
        return (f"pr:{repo}:{pr_num}", f"- {date_prefix}{action} [#{pr_num}]({pr_url}) in {repo_md}: {pr_title}")

    if ev_type == "CreateEvent":
        ref_type = payload.get("ref_type", "")
        if ref_type == "repository":
            return (f"create:{repo}", f"- {date_prefix}Created repository {repo_md}")
        return None

    if ev_type == "ReleaseEvent":
        rel = payload.get("release", {})
        tag = rel.get("tag_name", "")
        rel_url = rel.get("html_url", repo_url)
        return (f"rel:{repo}:{tag}", f"- {date_prefix}Released [`{tag}`]({rel_url}) on {repo_md}")

    if ev_type == "WatchEvent":
        return (f"star:{repo}", f"- {date_prefix}Starred [{repo}]({repo_url})")

    if ev_type == "IssuesEvent":
        action = payload.get("action", "")
        issue = payload.get("issue", {})
        num = issue.get("number")
        title = issue.get("title", "")
        url = issue.get("html_url", repo_url)
        if action in ("opened", "closed"):
            return (f"issue:{repo}:{num}", f"- {date_prefix}{action.capitalize()} issue [#{num}]({url}) in {repo_md}: {title}")

    return None


def fetch_recent_activity(limit: int = 5) -> str:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        raw = fetch_url(f"https://api.github.com/users/{USERNAME}/events/public?per_page=50", headers=headers)
        events = json.loads(raw.decode("utf-8"))
        seen_keys: set[str] = set()
        lines: list[str] = []
        for ev in events:
            formatted = format_event(ev)
            if not formatted:
                continue
            key, line = formatted
            if key in seen_keys:
                continue
            seen_keys.add(key)
            lines.append(line)
            if len(lines) >= limit:
                break
        return "\n".join(lines) if lines else "- Quiet lately — probably tinkering locally."
    except Exception as exc:
        print(f"Warning: failed to fetch activity: {exc}")
        return "- Check [GitHub activity](https://github.com/ZarXD) for recent updates."


def replace_section(content: str, name: str, replacement: str) -> str:
    pattern = re.compile(
        rf"(<!-- START_SECTION:{re.escape(name)} -->).*?(<!-- END_SECTION:{re.escape(name)} -->)",
        re.DOTALL,
    )
    if not pattern.search(content):
        raise ValueError(f"Missing section markers for '{name}'")
    return pattern.sub(rf"\1\n{replacement}\n\2", content, count=1)


def main() -> None:
    with open(README_PATH, "r", encoding="utf-8") as f:
        readme = f.read()

    blog_md = fetch_blog_posts(limit=5)
    activity_md = fetch_recent_activity(limit=5)
    now_wib = datetime.now(WIB).strftime("%b %d, %Y · %H:%M WIB")
    updated_md = f"<sub><a href=\"https://heyiza.xyz\">heyiza.xyz</a> · <a href=\"mailto:banghads09@gmail.com\">banghads09@gmail.com</a> · Auto-synced {now_wib}</sub>"

    readme = replace_section(readme, "blog", blog_md)
    readme = replace_section(readme, "activity", activity_md)
    readme = replace_section(readme, "updated", updated_md)

    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(readme)

    print("README.md updated successfully.")


if __name__ == "__main__":
    main()
