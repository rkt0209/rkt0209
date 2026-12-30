"""Draws assets/stats-light.svg and assets/stats-dark.svg from public GitHub data.

The past year is printed as a halftone: one dot per day, more ink on busier days.
Standard library only. GITHUB_TOKEN is optional and just raises the rate limit.
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

USER = "rkt0209"
ORG = "OpenPrinting"
ASSETS = Path(__file__).resolve().parent.parent / "assets"

THEMES = {
    "light": {"text": "#1f2328", "muted": "#59636e", "ink": "#0a7ea4", "empty": "#c4ccd4"},
    "dark": {"text": "#f0f6fc", "muted": "#9198a1", "ink": "#56c7ea", "empty": "#3d444d"},
}

WIDTH = 680
HEIGHT = 262
GRID_TOP = 150
RADII = [1.0, 2.4, 3.5, 4.6, 5.6]  # indexed by GitHub's activity level, 0 to 4


def fetch(url, token=None):
    headers = {"User-Agent": "profile-widget"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return r.read().decode("utf-8")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def count(kind, query):
    q = urllib.parse.quote(query)
    url = f"https://api.github.com/search/{kind}?q={q}&per_page=1"
    return json.loads(fetch(url, os.environ.get("GITHUB_TOKEN")))["total_count"]


def calendar():
    """Returns (contributions in the last year, [(date, level), ...] oldest first)."""
    html = fetch(f"https://github.com/users/{USER}/contributions")
    total = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
    days = []
    for cell in re.findall(r"<td[^>]*ContributionCalendar-day[^>]*>", html):
        day = re.search(r'data-date="([\d-]+)"', cell)
        level = re.search(r'data-level="(\d)"', cell)
        if day and level:
            days.append((date.fromisoformat(day[1]), int(level[1])))
    if not total or len(days) < 360:
        sys.exit("Could not read the contribution calendar; keeping the existing widget.")
    return total[1], sorted(days)


def draw(theme, stats, total, days):
    c = THEMES[theme]
    out = []

    def text(x, y, size, fill, value, extra=""):
        out.append(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{c[fill]}"{extra}>{value}</text>')

    for i, (value, label, note) in enumerate(stats):
        x = i * 236
        text(x, 40, 46, "text", f"{value:,}", ' font-weight="600" letter-spacing="-1.5"')
        text(x, 66, 15, "text", label)
        text(x, 86, 13, "muted", note)

    text(0, GRID_TOP - 20, 13, "muted", f"{total} contributions in the last year")

    first = days[0][0]
    offset = (first.weekday() + 1) % 7  # GitHub weeks start on Sunday
    weeks = ((days[-1][0] - first).days + offset) // 7 + 1
    edge = RADII[-1]
    pitch = (WIDTH - 2 * edge) / (weeks - 1)

    last_label = -4
    for day, level in days:
        week, row = divmod((day - first).days + offset, 7)
        x, y = edge + week * pitch, GRID_TOP + row * pitch
        fill = c["ink"] if level else c["empty"]
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{RADII[level]}" fill="{fill}"/>')
        if day.day == 1 and week - last_label >= 4 and week <= weeks - 3:
            text(round(x - edge, 1), GRID_TOP + 7 * pitch + 10, 12, "muted", day.strftime("%b"))
            last_label = week

    summary = ", ".join(f"{value:,} {label.lower()}" for value, label, _ in stats)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'width="{WIDTH}" height="{HEIGHT}" role="img" '
        "font-family=\"-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif\">\n"
        f"<title>{summary}, {total} contributions in the last year</title>\n" + "\n".join(out) + "\n</svg>\n"
    )


def main():
    merged = count("issues", f"type:pr is:merged author:{USER}")
    merged_org = count("issues", f"type:pr is:merged author:{USER} org:{ORG}")
    commits = count("commits", f"author:{USER}")
    commits_org = count("commits", f"author:{USER} org:{ORG}")
    issues = count("issues", f"type:issue author:{USER}")
    if not merged or not commits:
        sys.exit("GitHub search returned nothing; keeping the existing widget.")

    stats = [
        (merged, "Pull requests merged", f"{merged_org:,} in {ORG}"),
        (commits, "Commits", f"{commits_org:,} in {ORG}"),
        (issues, "Issues opened", "across public repositories"),
    ]
    total, days = calendar()
    ASSETS.mkdir(exist_ok=True)
    for theme in THEMES:
        svg = draw(theme, stats, total, days)
        (ASSETS / f"stats-{theme}.svg").write_text(svg, encoding="utf-8", newline="\n")
    print(stats, total, len(days))


if __name__ == "__main__":
    main()
