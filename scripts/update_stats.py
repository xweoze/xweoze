"""Refresh the profile from the public GitHub calendars, repository list and blog."""
import calendar
import json
import os
import re
import subprocess
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import certifications
import growth
import peer_calendar

USER = "xweoze"
ROOT = Path(__file__).resolve().parents[1]
BLOG_REPO = "https://github.com/xweoze/xweoze.github.io.git"
DEPLOYMENTS = "https://api.github.com/repos/xweoze/xweoze.github.io/deployments"
INK, CREAM, AMBER, MUTED, BORDER = "#14171c", "#f2eae0", "#f1b566", "#b7b4ad", "#383c42"


def read_url(url, api=False):
    headers = {"User-Agent": "xweoze-profile", "Accept-Language": "en-US"}
    if api:
        if urlsplit(url).netloc != "api.github.com":
            raise ValueError("Unexpected GitHub API host")
        headers["Accept"] = "application/vnd.github+json"
        if token := os.environ.get("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + token
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers=headers), timeout=30) as response:
                return response.read().decode("utf-8")
        except (URLError, TimeoutError) as error:
            if isinstance(error, HTTPError) and error.code == 403 and "Authorization" in headers:
                # An Actions token can be scoped to the profile repository while
                # Pages deployment receipts belong to the separate public blog.
                message = error.read().decode("utf-8", errors="replace").lower()
                if "resource not accessible by integration" in message:
                    return read_url(url)
            if isinstance(error, HTTPError) and error.code not in (408, 429, 500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)



def deployed_blog_revision():
    page = 1
    while True:
        batch = json.loads(read_url(f"{DEPLOYMENTS}?environment=github-pages&per_page=30&page={page}", api=True))
        if not isinstance(batch, list):
            raise ValueError("Expected a GitHub Pages deployment list")
        for deployment in batch:
            states = json.loads(read_url(f"{DEPLOYMENTS}/{int(deployment['id'])}/statuses?per_page=1", api=True))
            if states and states[0]["state"] == "success":
                sha = deployment["sha"]
                if not re.fullmatch("[0-9a-f]{40}", sha):
                    raise ValueError("Invalid GitHub Pages revision")
                return sha
        if len(batch) < 30:
            raise ValueError("No active successful GitHub Pages deployment")
        page += 1


def blog_deployments(root):
    """Return successful Pages publications in deployment order, including rollbacks."""
    path = root / "data/published-posts.json"
    saved = json.loads(path.read_text())["deployments"] if path.is_file() else []
    cached = {row["id"]: row for row in saved if "id" in row}
    receipts = {(row["revision"], row["deployed_at"]): row for row in saved}
    pending, seen = [], set()
    page = 1
    while True:
        batch = json.loads(read_url(f"{DEPLOYMENTS}?environment=github-pages&per_page=100&page={page}", api=True))
        if not isinstance(batch, list):
            raise ValueError("Invalid Pages deployment history")
        for deployment in batch:
            key = int(deployment["id"])
            if key in seen or not re.fullmatch("[0-9a-f]{40}", deployment["sha"]):
                raise ValueError("Inconsistent Pages deployment history")
            seen.add(key)
            if key not in cached:
                pending.append((key, deployment["sha"]))
            elif cached[key]["revision"] != deployment["sha"]:
                raise ValueError("A recorded deployment now has a different source revision")
        if len(batch) < 100:
            break
        page += 1

    def publication(deployment):
        key, sha = deployment
        page = 1
        successes = []
        while True:
            url = f"{DEPLOYMENTS}/{key}/statuses?per_page=100&page={page}"
            statuses = json.loads(read_url(url, api=True))
            if not isinstance(statuses, list):
                raise ValueError("Invalid Pages deployment status history")
            for state in statuses:
                if state["state"] == "success":
                    successes.append(datetime.fromisoformat(state["created_at"].replace("Z", "+00:00")))
            if len(statuses) < 100:
                break
            page += 1
        if successes:
            return {"id": key, "revision": sha, "deployed_at": min(successes).astimezone(timezone.utc).isoformat()}

    with ThreadPoolExecutor(max_workers=3) as pool:
        for row in pool.map(publication, pending):
            if row:
                receipts[row["revision"], row["deployed_at"]] = row
    return sorted(receipts.values(), key=lambda row: datetime.fromisoformat(row["deployed_at"]))


@contextmanager
def blog_checkout(revision):
    # Only the publication source and its history are needed. Archives, audio and
    # images can stay on GitHub during a scheduled refresh.
    with tempfile.TemporaryDirectory() as temporary:
        supplied = os.environ.get("BLOG_SOURCE")
        source = Path(supplied).resolve() if supplied else Path(temporary) / "blog"
        if not supplied:
            subprocess.run(["git", "clone", "--quiet", "--filter=blob:none", "--no-checkout",
                            "--single-branch", "--branch", "main", BLOG_REPO, str(source)], check=True)
            subprocess.run(["git", "-C", str(source), "sparse-checkout", "set", "_posts"], check=True)
            subprocess.run(["git", "-C", str(source), "checkout", "--quiet", "--detach", revision], check=True)
        def rev_parse(flag):
            return subprocess.check_output(["git", "-C", str(source), "rev-parse", flag], text=True).strip()
        if rev_parse("HEAD") != revision or rev_parse("--is-shallow-repository") != "false":
            raise ValueError("The blog checkout must include the full history of the deployed commit")
        yield source


def public_repositories():
    repos = {}
    page = 1
    while True:
        url = f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}"
        batch = json.loads(read_url(url, api=True))
        if not isinstance(batch, list):
            raise ValueError("GitHub did not return a repository list")
        for repo in batch:
            if repo["owner"]["login"].casefold() == USER and not repo["private"]:
                if repo["id"] in repos:
                    raise ValueError("Repository pages overlap. Retry with a consistent list.")
                repos[repo["id"]] = repo
        if len(batch) < 100:
            return sorted(repos.values(), key=lambda r: r["name"].casefold())
        page += 1


def label(x, y, text, size=16, color=CREAM, weight=400, anchor="start"):
    return (f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(text))}</text>')


def card(height, title, description, elements):
    content = "\n  ".join(elements)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="{height}" viewBox="0 0 420 {height}" role="img" aria-labelledby="title desc" lang="en">
  <title id="title">{escape(title)}</title>
  <desc id="desc">{escape(description)}</desc>
  <rect x=".5" y=".5" width="419" height="{height-1}" rx="12" fill="{INK}" stroke="{BORDER}"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif">
  {content}
  </g>
</svg>
'''


def contribution_card(days):
    monthly = Counter()
    for day, count in sorted(days.items()):
        monthly[day.year, day.month] += count
    months = list(monthly)
    total = sum(monthly.values())
    title = "Contribution history"
    alt = f"{total:,} GitHub contributions from {min(days)} through {max(days)}. " + ", ".join(
        f"{calendar.month_abbr[m]} {y}: {n:,}" for (y, m), n in monthly.items())
    elements = [label(22, 35, title, 22, weight=650), label(398, 36, f"{total:,}", 26, AMBER, 700, "end"),
                label(22, 61, "Monthly contributions", 16, MUTED)]
    left, right, top, bottom = 50, 384, 103, 253
    peak = max(monthly.values())
    order = 10 ** max(0, len(str(peak)) - 2)
    step = max(1, ((peak + 2 * order - 1) // (2 * order)) * order)
    for i in range(3):
        y = bottom - i * (bottom - top) / 2
        elements.extend([f'<path d="M{left} {y:g} H{right}" stroke="{BORDER}" stroke-dasharray="3 4"/>',
                         label(left - 8, y + 5, i * step, 15, MUTED, anchor="end")])
    points = []
    for i, (year, month) in enumerate(months):
        x = left + (right - left) * i / max(1, len(months)-1)
        y = bottom - (bottom - top) * monthly[year, month] / (2 * step)
        points.append((x, y))
        if i in {0, len(months)//2, len(months)-1}:
            elements.append(label(x, 282, f"{calendar.month_abbr[month]} ’{year%100:02}", 15, MUTED, anchor="middle"))
    curve = "M" + " L".join(f"{x:g} {y:g}" for x, y in points)
    elements.extend([f'<path d="{curve} V{bottom} H{left} Z" fill="{AMBER}" fill-opacity=".10"/>',
                     f'<path d="{curve}" fill="none" stroke="{AMBER}" stroke-width="3" stroke-linejoin="round"/>'])
    for (x, y), count in zip(points, monthly.values()):
        if count:
            elements.append(f'<circle cx="{x:g}" cy="{y:g}" r="3.5" fill="{AMBER}"/>')
    return card(310, title, alt, elements), alt


def activity_card(days, repos):
    title = "Activity snapshot"
    active = sum(count > 0 for count in days.values())
    peak = max(days.values())
    alt = f"{active:,} active days, {peak:,} contributions on the busiest day, {len(repos):,} public repositories as of {max(days)}."
    elements = [label(22, 36, title, 22, weight=650)]
    for i, (value, name) in enumerate(((active, "Active days"), (peak, "Peak day"), (len(repos), "Public repos"))):
        x = 22 + i * 135
        elements.extend([label(x, 92, f"{value:,}", 33, AMBER, 650), label(x, 120, name, 17)])
    return card(162, title, alt, elements), alt


def language_card(repos):
    title = "Primary languages"
    ranked = sorted(Counter(r["language"] for r in repos if r["language"]).items(), key=lambda p: (-p[1], p[0]))
    total = sum(n for _, n in ranked)
    omitted = len(repos) - total
    detail = f"{total} classified · {omitted} unclassified"
    alt = title + " by public repository count. " + ", ".join(f"{name} {n}/{total}" for name, n in ranked) + ". " + detail
    elements = [label(22, 36, title, 22, weight=650), label(22, 61, detail, 16, MUTED)]
    values = ranked[:3]
    if len(ranked) > 3:
        values.append(("Other", sum(n for _, n in ranked[3:])))
    for i, (name, n) in enumerate(values):
        y = 93 + i * 33
        # Each language has its own label row so full GitHub Linguist names fit.
        elements.extend([label(22, y, name, 16), label(396, y, f"{n} / {total}", 16, MUTED, anchor="end"),
                         f'<rect x="22" y="{y+5}" width="374" height="4" rx="2" fill="{BORDER}"/>',
                         f'<rect x="22" y="{y+5}" width="{374*n/total:g}" height="4" rx="2" fill="{AMBER}"/>'])
    if not total:
        elements.append(label(22, 95, "No classified repositories", 17))
    return card(96 + max(1, len(values))*33, title, alt, elements), alt


def github_notes(days, repos):
    start, end = min(days), max(days)
    monthly = Counter()
    for day, count in sorted(days.items()):
        monthly[day.strftime("%Y-%m")] += count
    results = [
        "# GitHub activity sources", "",
        f"The calendar covers {start} through {end}, inclusive. The window ends on the current UTC date. "
        "GitHub assigns the day shown for each contribution. A refresh during the day can precede later activity.", "",
        "## Contribution history", "",
        "Monthly totals use the exact counts in the public calendar tooltips. The first and last months can be partial. "
        "Active days have at least one contribution. Peak day is the largest daily count. "
        "The calendar can include commits, issues, reviews, pull requests and anonymized private activity, depending on the account’s settings.", "",
        "[Public profile](https://github.com/xweoze) · [GitHub counting rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference)", "",
        "| Month | Contributions |", "| --- | ---: |",
        *(f"| {month} | {count:,} |" for month, count in monthly.items()), "",
        "## Repository coverage", "",
        f"Repository and language counts use the owner’s public repository list at refresh ({end}). "
        "Each repository with a primary language contributes one vote. Forks are eligible. "
        "Unclassified repositories appear in the public repository count only. Historical contribution counts can include activity in other owners’ repositories.", "",
        "[Public repository list](https://api.github.com/users/xweoze/repos?type=owner&per_page=100) · [GitHub repository API](https://docs.github.com/en/rest/repos/repos#list-repositories-for-a-user)", "",
        "| Repository | Primary language | Fork |", "| --- | --- | --- |",
        *(f'| [{r["name"]}]({r["html_url"]}) | {r["language"] or "Unclassified"} | {"Yes" if r["fork"] else "No"} |' for r in repos), "",
        "## Earlier cards", "",
        "The November 26, 2026 snapshot showed 31 contributions and eight public repositories. Four had a primary language. "
        "The next day’s snapshot showed 43 contributions and three public repositories, all classified. The cards preserve what the sources returned on each date. "
        "The repository history does not identify the cause of the change.", "",
        "[November 26 snapshot](https://github.com/xweoze/xweoze/blob/7151ae2ce816e259660123281e4be19f797b5f44/README.md) · "
        "[November 27 snapshot](https://github.com/xweoze/xweoze/blob/b5d95e268260d1f7c4b07f430a90bb0a47f2de46/README.md)", "",
        "## Refresh", "",
        "The existing profile workflow runs daily at 16:23 UTC. Changes to the credential or competition inventory, badge assets and generator code trigger it on the default branch. "
        "Published blog changes are picked up on the next run. The workflow also supports manual runs and the optional `blog-published` repository dispatch event.", "",
        "To regenerate locally, install the packages in `scripts/growth-requirements.txt` and run `python3 scripts/update_stats.py`. "
        "The generator reads GitHub Pages’ active deployment and retrieves its post history. Set `BLOG_SOURCE` to reuse a complete local checkout of that revision. "
        "A source error aborts the refresh. A subsequent successful run updates the existing files.", "",
        "[Back to profile](../README.md)", "",
    ]
    return "\n".join(results)


def image_link(asset, alt, target, width):
    return (f'<a href="{target}"><img src="assets/{asset}.svg" width="{width}" '
            f'alt="{escape(alt, quote=True)}"></a>')


def replace_section(current, name, body):
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    if current.count(start) != 1 or current.count(end) != 1 or current.index(start) > current.index(end):
        raise ValueError(f"README needs one ordered pair of {name} markers")
    return re.sub(re.escape(start) + ".*?" + re.escape(end),
                  lambda _: f"{start}\n{body.strip()}\n{end}", current, flags=re.S)


def generate(root, end):
    start = end - timedelta(days=364)
    inventory = certifications.load_certifications(root)
    cert_section = certifications.render_certifications(inventory, end)
    days = peer_calendar.calendar_days(USER, start, end, read_url)
    repos = public_repositories()
    revision = deployed_blog_revision()
    receipts = blog_deployments(root)
    releases = [(row["revision"], datetime.fromisoformat(row["deployed_at"])) for row in receipts]
    if not releases or releases[-1][0] != revision:
        raise ValueError("The active Pages release does not match its publication history")
    with blog_checkout(revision) as source:
        outputs, growth_alt, counts = growth.build(root, start, end, inventory, read_url, source, releases)
    outputs["data/published-posts.json"] = json.dumps({"deployments": receipts}, indent=2) + "\n"
    if revision != deployed_blog_revision():
        raise ValueError("The published blog changed during refresh. Retry with the new deployment.")
    peer_svg, peer_alt, peer_notes = peer_calendar.peer_report(USER, days, read_url)
    contributions, contribution_alt = contribution_card(days)
    activity, activity_alt = activity_card(days, repos)
    languages, language_alt = language_card(repos)
    period = f"{start:%b %d, %Y} – {end:%b %d, %Y}"
    count = counts["competitions"]
    competition_text = "Unknown" if count is None else str(count)
    stats = f"""
## Personal growth

{period} · 365 days

| Activity | Last 365 days |
| --- | ---: |
| New blog posts | {counts["posts"]:,} |
| Credentials earned | {counts["credentials"]:,} |
| Competitions entered | {competition_text} |

{image_link("growth", growth_alt, "docs/growth.md", 520)}

[Growth criteria and evidence](docs/growth.md)

## GitHub activity

{period} · Peer comparison includes all current mutual follows.

<p>
{image_link("contributions", contribution_alt, "docs/github.md", 400)}
{image_link("peers", peer_alt, "docs/peers.md", 400)}
</p>
<p>
{image_link("activity", activity_alt, "docs/github.md", 400)}
{image_link("languages", language_alt, "docs/github.md", 400)}
</p>

[Activity and language counts](docs/github.md) · [Comparison group and limits](docs/peers.md)
"""
    current = (root / "README.md").read_text()
    readme = replace_section(replace_section(current, "certifications", cert_section), "stats", stats)
    outputs.update({"README.md": readme, "assets/contributions.svg": contributions,
                    "assets/activity.svg": activity, "assets/languages.svg": languages,
                    "assets/peers.svg": peer_svg, "docs/github.md": github_notes(days, repos),
                    "docs/peers.md": peer_notes})
    return outputs


def save(root, outputs):
    # Finish every fetch and render before touching a tracked output. Stage files
    # on the same filesystem for atomic replacement and roll back a write failure.
    with tempfile.TemporaryDirectory(dir=root) as temporary:
        stage = Path(temporary)
        changed = []
        for name, text in outputs.items():
            target = root / name
            old = target.read_bytes() if target.exists() else None
            updated = text.encode("utf-8")
            if old == updated:
                continue
            staged = stage / name
            staged.parent.mkdir(parents=True, exist_ok=True)
            staged.write_bytes(updated)
            changed.append((target, staged, old))
        replaced = []
        try:
            for target, staged, old in changed:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(staged, target)
                replaced.append((target, old))
        except BaseException:
            for target, old in reversed(replaced):
                if old is None:
                    target.unlink()
                else:
                    target.write_bytes(old)
            raise


if __name__ == "__main__":
    save(ROOT, generate(ROOT, datetime.now(timezone.utc).date()))
