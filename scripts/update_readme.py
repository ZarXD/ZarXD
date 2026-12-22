#!/usr/bin/env python3
"""Auto-update ZarXD/ZarXD README.md with visual heyiza.xyz article cards and GitHub activity."""

from __future__ import annotations

import email.utils
import html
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


def fetch_og_image(article_url: str) -> str:
    try:
        page = fetch_url(article_url).decode("utf-8", errors="ignore")
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', page, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', page, re.I)
        if m:
            return m.group(1).strip()
    except Exception as exc:
        print(f"Warning: failed to fetch og:image for {article_url}: {exc}")
    return "https://heyiza.xyz/og/default.png"


def truncate(text: str, max_len: int = 62) -> str:
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def fetch_blog_cards(limit: int = 3) -> str:
    try:
        raw = fetch_url(RSS_URL)
        root = ET.fromstring(raw)
        items = root.findall("./channel/item")[:limit]
        if not items:
            return '<p align="center">No articles found yet.</p>'

        posts = []
        for item in items:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            cats = [c.text.strip() for c in item.findall("category") if c.text and c.text.strip() != "Notes"]
            tag = cats[0] if cats else "Notes"
            date_str = ""
            if pub_raw:
                try:
                    dt = email.utils.parsedate_to_datetime(pub_raw)
                    date_str = dt.strftime("%b %d, %Y")
                except Exception:
                    date_str = ""
            og = fetch_og_image(link)
            posts.append({
                "title": title,
                "short_title": truncate(title, 62),
                "link": link,
                "date": date_str,
                "tag": tag,
                "og": og,
            })

        width = f"{100 // len(posts)}%"
        img_cells = []
        title_cells = []
        meta_cells = []
        for p in posts:
            esc_title = html.escape(p["title"], quote=True)
            esc_short = html.escape(p["short_title"])
            esc_link = html.escape(p["link"], quote=True)
            esc_og = html.escape(p["og"], quote=True)
            esc_meta = f"📅 {html.escape(p['date'])} &nbsp;•&nbsp; 🏷️ {html.escape(p['tag'])}"

            img_cells.append(
                f'<td align="center" valign="middle" width="{width}">\n'
                f'  <a href="{esc_link}">\n'
                f'    <img src="{esc_og}" alt="{esc_title}" width="100%" />\n'
                f'  </a>\n'
                f'</td>'
            )
            title_cells.append(
                f'<td align="center" valign="top" width="{width}" height="68">\n'
                f'  <strong><a href="{esc_link}" title="{esc_title}">{esc_short}</a></strong>\n'
                f'</td>'
            )
            meta_cells.append(
                f'<td align="center" valign="middle" width="{width}" height="32">\n'
                f'  <sub>{esc_meta}</sub>\n'
                f'</td>'
            )

        table = (
            '<table width="100%" cellpadding="10" cellspacing="0">\n'
            "<tr>\n" + "\n".join(img_cells) + "\n</tr>\n"
            "<tr>\n" + "\n".join(title_cells) + "\n</tr>\n"
            "<tr>\n" + "\n".join(meta_cells) + "\n</tr>\n"
            "</table>\n"
            '<p align="right">\n'
            '  <a href="https://heyiza.xyz/blog"><strong>View all articles on heyiza.xyz →</strong></a>\n'
            "</p>"
        )
        return table
    except Exception as exc:
        print(f"Warning: failed to fetch RSS: {exc}")
        return '<p align="center"><a href="https://heyiza.xyz/blog">Read latest articles on heyiza.xyz →</a></p>'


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

    blog_cards = fetch_blog_cards(limit=3)
    now_wib = datetime.now(WIB).strftime("%b %d, %Y · %H:%M WIB")
    updated_md = f"<sub>Auto-synced via GitHub Actions · {now_wib}</sub>"

    readme = replace_section(readme, "blog", blog_cards)
    readme = replace_section(readme, "updated", updated_md)

    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(readme)

    print("README.md updated successfully.")


if __name__ == "__main__":
    main()
