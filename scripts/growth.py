"""Build the public learning record from deployed articles and verified credentials."""
import json
import re
import subprocess

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET

import markdown
import yaml

SITE = 'https://xweoze.github.io/'
INDEX = urljoin(SITE, 'assets/js/data/search.json')
SITEMAP = urljoin(SITE, 'sitemap.xml')
KST = timezone(timedelta(hours=9))


def link_url(value):
    if not isinstance(value, str) or urlsplit(value).scheme not in ('http', 'https') or not urlsplit(value).hostname:
        raise ValueError(f'Expected an HTTP source link, got {value!r}')
    return quote(value, safe=':/?&=%#@+~')


def post_url(value):
    value = urljoin(SITE, value)
    parts = urlsplit(value)
    if parts.netloc != urlsplit(SITE).netloc or parts.scheme != 'https' or parts.fragment or parts.query:
        raise ValueError(f'Unexpected blog URL {value!r}')
    return SITE.rstrip('/') + quote(unquote(parts.path), safe='/@-._~')


def md(value):
    return re.sub(r'([\\`*_{}\[\]()<>|])', r'\\\1', ' '.join(value.split()))


def local_day(value):
    normalized = re.sub(r'\s*([+-]\d{2}):?(\d{2})$', r'\1:\2', value).replace('Z', '+00:00')
    stamp = datetime.fromisoformat(normalized)
    if stamp.utcoffset() is None:
        raise ValueError(f'Missing publication timezone in {value!r}')
    return stamp.astimezone(KST).date()


class Article(HTMLParser):
    """Read only the rendered post body. Chirpy's nav, tags and sidebar share links."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_article = False
        self.body_depth = 0
        self.saw_body = False
        self.body = []
        self.meta = {}
        self.canonical = None
        self.artifacts = []
        self.references = []
        self.sample = None
        self.anchor = None
        self.ordered_items = None
        self.paragraphs = []
        self.paragraph = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta' and 'property' in attrs:
            self.meta[attrs['property']] = attrs.get('content', '')
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical = attrs['href']
        if tag == 'article':
            self.in_article = True
        if tag == 'div' and self.in_article and (self.body_depth or 'content' in attrs.get('class', '').split()):
            self.body_depth += 1
            self.saw_body = True
        if not self.body_depth:
            return
        if tag == 'p':
            self.paragraph = []
        if tag in ('pre', 'blockquote', 'figcaption') and self.sample is None and 'lineno' not in attrs.get('class', '').split():
            self.sample = (tag, [])
        if tag == 'ol' and self.ordered_items is None:
            self.ordered_items = 0
        if tag == 'li' and self.ordered_items is not None:
            self.ordered_items += 1
        if tag == 'a' and attrs.get('href'):
            self.anchor = (attrs['href'], [])

    def handle_data(self, data):
        if self.body_depth:
            self.body.append(data)
            if self.paragraph is not None:
                self.paragraph.append(data)
            if self.sample:
                self.sample[1].append(data)
            if self.anchor:
                self.anchor[1].append(data)

    def handle_endtag(self, tag):
        if self.body_depth:
            if tag == 'p' and self.paragraph is not None:
                self.paragraphs.append(' '.join(''.join(self.paragraph).split()))
                self.paragraph = None
            if self.sample and tag == self.sample[0]:
                text = ' '.join(''.join(self.sample[1]).split())
                if text:
                    kind = {'pre': 'worked example', 'blockquote': 'quoted passage', 'figcaption': 'figure caption'}[tag]
                    self.artifacts.append((kind, text[:100]))
                self.sample = None
            if tag == 'ol' and self.ordered_items is not None:
                if self.ordered_items >= 2:
                    self.artifacts.append(('procedure', f'{self.ordered_items} numbered steps'))
                self.ordered_items = None
            if tag == 'a' and self.anchor:
                href, words = self.anchor
                anchor_text = ' '.join(''.join(words).split())
                self.references.append((href, anchor_text))
                self.anchor = None
            if tag == 'div':
                self.body_depth -= 1
        if tag == 'article':
            self.in_article = False


def inspect_body(body, url):
    article = Article()
    rendered = markdown.markdown(body, extensions=['fenced_code', 'tables'])
    article.feed('<article><div class="content">' + rendered + '</div></article>')
    article.close()
    evidence = {}
    if ''.join(article.body).strip():
        evidence['account'] = 'published text'
    if article.artifacts:
        kind, example = article.artifacts[0]
        evidence['work'] = f'{kind} ({md(example)})'
    for href, label in article.references:
        target = urljoin(url, href)
        parts = urlsplit(target)
        if (not label or href.startswith(('#', '{{', '{%')) or parts.scheme not in ('http', 'https') or
                not parts.path.strip('/') or target.split('#')[0] == url or
                (parts.hostname == 'github.com' and '/' not in parts.path.strip('/'))):
            continue
        evidence['support'] = f'[linked resource]({link_url(target)})'
        break
    return evidence, article.paragraphs


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args]).decode('utf-8')


def manuscript(text):
    parts = re.split(r'(?m)^---[ \t]*\r?$', text.lstrip('\ufeff'), maxsplit=2)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError('Post is missing Jekyll front matter')
    meta = yaml.safe_load(parts[1])
    if not isinstance(meta, dict):
        raise ValueError('Invalid post front matter')
    return meta, parts[2]


def article_identity(repo, revision, path, meta):
    if meta.get('profile_id'):
        return str(meta['profile_id'])
    log = git(repo, 'log', '--first-parent', '--follow', '--find-renames', '--name-status', '-z',
              '--format=%x1e%H%x00', revision, '--', path)
    for entry in log.split('\x1e')[1:]:
        sha, change = entry.split('\0', 1)
        fields = change.lstrip('\0\n').rstrip('\0').split('\0')
        if fields[0] == 'A' and len(fields) == 2:
            return f'{sha}:{fields[1]}'
    raise ValueError(f'Cannot establish the original article identity for {path} at {revision}')


def live_posts(read_url):
    index = json.loads(read_url(INDEX))
    sitemap = ET.fromstring(read_url(SITEMAP))
    ns = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
    if not isinstance(index, list) or sitemap.tag != ns + 'urlset':
        raise ValueError('Unexpected blog index or sitemap format')
    mapped = {post_url(node.text) for node in sitemap.findall(f'{ns}url/{ns}loc')}
    if SITE not in mapped:
        raise ValueError('Incomplete blog sitemap')
    indexed = {post_url(row['url']) for row in index}
    if len(indexed) != len(index) or indexed - mapped or {u for u in mapped if u.startswith(SITE + 'posts/')} - indexed:
        raise ValueError('Blog index and sitemap disagree on published posts')
    result = {}
    for row in index:
        url, day = post_url(row['url']), local_day(row['date'])
        article = Article()
        article.feed(read_url(url))
        article.close()
        if not article.saw_body or article.in_article or article.body_depth or not article.canonical or post_url(article.canonical) != url:
            raise ValueError(f'Incomplete or unexpected article at {url}')
        if local_day(article.meta['article:published_time']) != day:
            raise ValueError(f'Publication dates disagree at {url}')
        result[url] = (day, row['title'])
    return result


def source_stamp(meta, path):
    value = meta.get('date') or Path(path).name[:10]
    if isinstance(value, date):
        value = value.isoformat()
    normalized = re.sub(r'\s*([+-]\d{2}):?(\d{2})$', r'\1:\2', value).replace('Z', '+00:00')
    stamp = datetime.fromisoformat(normalized)
    return stamp if stamp.utcoffset() is not None else stamp.replace(tzinfo=KST)


def load_reviews(root):
    reviews = json.loads((root / 'data/article-reviews.json').read_text())
    seen, quotes = set(), set()
    for row in reviews:
        who, sha, criterion, passage = (row[key] for key in ('article', 'revision', 'criterion', 'quote'))
        if not who or not re.fullmatch('[0-9a-f]{40}', sha) or criterion not in ('action', 'result', 'application'):
            raise ValueError('Invalid article review identity, deployed revision or criterion')
        slot = 'work' if criterion == 'action' else 'support'
        if not passage.strip() or (who, sha, slot) in seen or (who, sha, passage) in quotes:
            raise ValueError('Each evidence point needs a separate, nonempty passage')
        seen.add((who, sha, slot))
        quotes.add((who, sha, passage))
    return reviews


def blog_events(root, repo, read_url, end, deployments):
    # Cache official receipts so a shortened API history cannot erase an old milestone.
    registry_file = root / 'data/published-posts.json'
    registry = json.loads(registry_file.read_text()) if registry_file.exists() else {'deployments': []}
    receipts = {(row['revision'], datetime.fromisoformat(row['deployed_at'])) for row in registry['deployments']}
    receipts.update(deployments)
    if len({when for _, when in receipts}) != len(receipts):
        raise ValueError('Two different Pages versions share a deployment timestamp')
    ordered = sorted(receipts, key=lambda row: row[1])
    if not ordered or ordered[-1][0] != git(repo, 'rev-parse', 'HEAD').strip():
        raise ValueError('Most recent successful deployment and blog checkout disagree')
    for sha, when in ordered:
        if not re.fullmatch('[0-9a-f]{40}', sha) or when.utcoffset() is None:
            raise ValueError('Invalid deployment receipt')
    current = live_posts(read_url)
    blob_cache, points, recorded = {}, {}, {}
    events, previous_paths, known_urls, known_titles = [], {}, {}, {}
    reviews = load_reviews(root)
    matched_reviews, active_reviews = set(), {}
    evaluated, previous_titles = {}, {}
    for revision, when in ordered:
        published = when.astimezone(KST).date()
        present, source_urls, titles = {}, {}, {}
        added = set()
        for entry in git(repo, 'ls-tree', '-rz', revision).rstrip('\0').split('\0'):
            if not entry:
                continue
            info, path = entry.split('\t', 1)
            name = Path(path)
            if '_posts' not in name.parts or not re.match(r'^\d{4}-\d\d-\d\d-.+\.(md|markdown|html)$', name.name, re.I):
                continue
            blob = info.split()[2]
            if blob not in blob_cache:
                blob_cache[blob] = manuscript(git(repo, 'cat-file', 'blob', blob))
            meta, body = blob_cache[blob]
            stamp = source_stamp(meta, path)
            if meta.get('published', True) is False or stamp > when:
                continue
            slug = meta.get('slug') or name.stem[11:]
            url = post_url(meta.get('permalink') or f'/posts/{slug}/')
            title = str(meta.get('title') or '').strip()
            if not title or url in source_urls:
                raise ValueError(f'Duplicate article URL or empty title at {revision}: {url}')
            source_urls[url] = (stamp.astimezone(KST).date(), title)
            if path in previous_paths:
                key = previous_paths[path]
                if meta.get('profile_id') and str(meta['profile_id']) != key:
                    raise ValueError(f'Existing stable ID changed for {path}')
            else:
                key = article_identity(repo, revision, path, meta)
            if key in present.values():
                raise ValueError(f'Two public paths share the same identity: {path}')
            if known_urls.get(url, key) != key:
                raise ValueError(f'New source identity at a recorded permalink: {url}. Preserve its original profile_id or reconcile the history.')
            if key not in recorded and title in known_titles and known_titles[title] not in previous_paths.values():
                raise ValueError(f'Reappearing article with ambiguous identity: {title}')
            if key not in recorded:
                added.add(key)
            present[path], known_urls[url], known_titles[title] = key, key, key
            titles[key] = title
            if (blob, url) not in evaluated:
                evaluated[blob, url] = inspect_body(body, url)
            automatic, paragraphs = evaluated[blob, url]
            evidence = automatic.copy()
            matched_slots, matched_quotes = set(), set()
            for i, row in enumerate(reviews):
                if row['revision'] != revision or row['article'] not in (key, url):
                    continue
                if not any(row['quote'] in paragraph for paragraph in paragraphs):
                    raise ValueError(f'Review passage is absent in the claimed deployment for {url}')
                slot = 'work' if row['criterion'] == 'action' else 'support'
                if slot in matched_slots or row['quote'] in matched_quotes:
                    raise ValueError(f'Duplicate review evidence for {url} at {revision}')
                matched_slots.add(slot)
                matched_quotes.add(row['quote'])
                active_reviews[key, slot] = row
                matched_reviews.add(i)
            for slot in ('work', 'support'):
                reviewed = active_reviews.get((key, slot))
                if reviewed and any(reviewed['quote'] in paragraph for paragraph in paragraphs):
                    evidence[slot] = f'{reviewed["criterion"]} · “{md(reviewed["quote"])}”'
            delta = len(evidence) - points.get(key, 0)
            if key not in recorded or delta:
                kind = 'revision' if key in recorded else 'blog'
                source = f'https://github.com/xweoze/xweoze.github.io/blob/{revision}/{quote(path)}'
                detail = ('First public deployment' if kind == 'blog' else 'Published revision')
                detail += ' · ' + (', '.join(evidence.values()) or 'No qualifying features remain')
                if url in current:
                    detail += f' · [Read article]({url})'
                events.append((published, kind, title, source, delta, detail))
            points[key] = len(evidence)
            recorded[key] = url
        removed_titles = {title for old_id, title in previous_titles.items() if old_id not in titles}
        if any(titles[new_id] in removed_titles for new_id in added):
            raise ValueError('Possible rewritten rename in published posts. Verify its original profile_id.')
        previous_paths, previous_titles = present, titles
    if len(matched_reviews) != len(reviews):
        raise ValueError('Review references an unverified article or deployment')
    if source_urls != current:
        raise ValueError('The deployed source tree disagrees with the live post titles, dates or canonical locations')
    registry = {'deployments': [{'revision': sha, 'deployed_at': when.astimezone(timezone.utc).isoformat()} for sha, when in ordered]}
    return [event for event in events if event[0] <= end], json.dumps(registry, indent=2) + '\n'


def competition_count(root, start, end):
    ledger = json.loads((root / 'data/competitions.json').read_text())
    ids, event_dates, items = set(), set(), []
    for item in ledger['participations']:
        event_id, title = item['id'].strip(), item['title'].strip()
        source = link_url(item['source'])
        if not event_id or not title or event_id in ids:
            raise ValueError('Competition records need unique event IDs and titles')
        ids.add(event_id)
        day = date.fromisoformat(item['date'])
        identity = (title.casefold(), day)
        if identity in event_dates:
            raise ValueError('Duplicated competition on the same date')
        event_dates.add(identity)
        if start <= day <= end:
            items.append(f'{day} · [{md(title)}]({source})')
    covered = set()
    coverage_sources = []
    for period in ledger['coverage']:
        left, right = date.fromisoformat(period['start']), date.fromisoformat(period['end'])
        if left > right:
            raise ValueError('Competition coverage has reversed dates')
        source = link_url(period['source'])
        first, last = max(left, start), min(right, end)
        if first <= last:
            coverage_sources.append(f'[{left} through {right}]({source})')
            covered.update(first + timedelta(days=i) for i in range((last - first).days + 1))
    complete = len(covered) == (end - start).days + 1
    total = len(items) if complete else (f'{len(items)} documented' if items else None)
    return total, sorted(items), coverage_sources


def growth_chart(events, start, end):
    by_day = Counter()
    totals = Counter()
    for day, kind, _, _, points, _ in events:
        by_day[day] += points
        totals['blog' if kind == 'revision' else kind] += points
    opening = sum(points for day, points in by_day.items() if day < start)
    total = sum(totals.values())
    span = max(1, (end - start).days)
    balance = opening
    max_y = max(1, opening)
    for day in sorted(d for d in by_day if start <= d <= end):
        balance += by_day[day]
        max_y = max(max_y, balance)
    y = lambda score: 147 - 73 * score / max_y
    points = [f'M44 {y(opening):.2f}']
    running = opening
    for day in sorted(d for d in by_day if start <= d <= end):
        running += by_day[day]
        x = 44 + (day - start).days / span * 344
        points.append(f'H{x:.2f} V{y(running):.2f}')
    points.append('H388')
    path = ' '.join(points)
    title = 'Learning record'
    alt = (f'Cumulative personal learning points, {start} through {end}. Opening {opening}, closing {total}. '
           f'Articles {totals["blog"]} points. Credentials {totals["credential"]} points.')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="205" viewBox="0 0 420 205" role="img" aria-labelledby="title desc" lang="en">
<title id="title">{title}</title><desc id="desc">{escape(alt)}</desc>
<rect x="0.5" y="0.5" width="419" height="204" rx="12" fill="#14171c" stroke="#474744"/>
<g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" fill="#f2eae0">
<text x="20" y="31" font-size="20" font-weight="650">{title}</text>
<text x="401" y="31" text-anchor="end" font-size="20" font-weight="650" fill="#f1b566">{total:,} pts</text>
<text x="20" y="54" font-size="17" fill="#b7b4ad">Articles {totals['blog']:,} pts  ·  Credentials {totals['credential']:,} pts</text>
<path d="M44 74 H388 M44 147 H388" stroke="#454341" stroke-dasharray="3 4"/>
<text x="35" y="79" font-size="17" fill="#b7b4ad" text-anchor="end">{max_y}</text><text x="35" y="152" font-size="17" fill="#b7b4ad" text-anchor="end">0</text>
<path d="{path} V147 H44 Z" fill="#f1b566" fill-opacity=".09"/>
<path d="{path}" fill="none" stroke="#f1b566" stroke-width="2.5" stroke-linejoin="round"/>
<circle cx="388" cy="{y(total):.2f}" r="3.5" fill="#f1b566"/>
<text x="44" y="177" font-size="17" fill="#b7b4ad">{start:%d %b %Y}</text><text x="388" y="177" font-size="17" fill="#b7b4ad" text-anchor="end">{end:%d %b %Y}</text>
</g></svg>
'''
    return svg, alt


def build(root, start, end, inventory, read_url, blog_source, deployments):
    """Render in memory so a partial source failure cannot replace a good report."""
    root = Path(root)
    events, registry = blog_events(root, blog_source, read_url, end, deployments)
    weights = inventory['level_weights']
    for cred in inventory['credentials']:
        day = date.fromisoformat(cred['earned'])
        if day > end:
            continue
        points = weights.get(cred['issuer'], {}).get('levels', {}).get(cred['level'], 1)
        source = link_url(cred['certificate'])
        events.append((day, 'credential', cred['title'], source, points,
                       f'{md(cred["issuer"])} · [{md(cred["level"])}]({link_url(cred["level_source"])})'))
    competition, entries, coverage = competition_count(root, start, end)
    counts = {'posts': sum(day >= start and kind == 'blog' for day, kind, *_ in events),
              'credentials': sum(day >= start and kind == 'credential' for day, kind, *_ in events),
              'competitions': competition}
    chart, alt = growth_chart(events, start, end)
    lines = ['# Learning record', '', f'Updated for {end}. Dates use Asia/Seoul. The activity counts cover {start} through {end}, including both dates.', '',
             '## How the chart works', '',
             'The line starts with points from older records and steps up on the original publication or award date. Each publication or credential counts once. When a deployed article gains or loses a qualifying feature, only the change in points appears on the date the new version went live. A layout, tag, or cosmetic edit with identical evidence earns no points. For a renewal, keep the original award ID and earned date, then update its expiry and proof link. Each issuer and award title can appear only once. Expiration does not erase an earned milestone.', '',
             'These are personal tracking weights. A post can earn one point for each of three observable features.', '',
             '1. Published text in the article body.',
             '2. Supporting material in the body. A code example, quoted passage, captioned figure, ordered procedure of two or more steps, or reviewed passage describing an action the author took qualifies once.',
             '3. Support for the account. A named link to a specific resource, or a reviewed passage describing an observed result or an application of learning, qualifies once. Navigation, self-links, domain landing pages and bare GitHub user profiles do not qualify.', '',
             'The same test applies across topics. Development can show code and a repository, reading can pair a passage with the book entry, experience can pair a captioned result with an event report, and study can pair steps with a manual. A prose-only review can earn the full three points with an exact passage describing the work and a different passage showing what the author observed or applied. For instance, a reading note might describe testing the book’s advice and explain the outcome. The scale measures visible documentation features. It cannot establish originality, competence or hiring prospects.', '',
             'Optional human reviews store `article` (stable identity or canonical URL), `revision` (full SHA of a successful deployment), `criterion` (`action`, `result` or `application`) and `quote` (an exact passage from a body paragraph with normalized whitespace). Each passage earns at most one point. A review applies from that deployment while its passage is present. Structural evidence and reviewed text share the same point ceiling. [Reviewed passages](../data/article-reviews.json)', '',
             'Verified awards use the issuer’s published level. This profile assigns the point weights below. A level without a documented weight earns one base point. New issuer scales can be added to the inventory with an official level reference. [Credential inventory](../data/certifications.json)', '',
             '| Issuer and official levels | Profile points |', '| --- | --- |',
             *(f'| [{md(issuer)}]({link_url(rule["source"])}) | ' + ', '.join(f'{md(level)} {points}' for level, points in rule["levels"].items()) + ' |' for issuer, rule in weights.items()), '',
             'The deployed blog supplies its complete search index and sitemap. The generator checks the post lists, canonical links and publication dates against the live article. Each successfully deployed Git tree supplies the published article bodies. The first public deployment earns the publication count. Later successful deployments apply only score differences, including decreases, on their actual deployment dates. Edits reverted between deployments, drafts and future-dated posts earn no points. The baseline is the earliest verified deployment retained in the receipt history. A removed article keeps its historic credit. Git renames share a stable identity. If a rewrite loses Git rename detection, the author can carry the original `profile_id` into the new front matter. Ambiguous lineage requires reconciliation. [Successful deployment receipts](../data/published-posts.json) · [Published index](' + INDEX + ') · [Sitemap](' + SITEMAP + ') · [Blog repository](https://github.com/xweoze/xweoze.github.io)', '',
             '## Scored records', '', '| Date | Record | Points | Evidence |', '| --- | --- | ---: | --- |']
    for day, kind, title, source, pts, detail in sorted(events, key=lambda e: (e[0], e[2]), reverse=True):
        lines.append(f'| {day} | [{md(title)}]({source}) | {pts} | {detail} |')
    lines.extend(['', '## Competition participation', '',
                  'The annual figure counts distinct events entered in the date window. Multiple rounds or results from one entry share an event ID. A blog mention, preparation or registration alone does not verify participation. For each verified entry, the ledger stores its `id`, `title`, participation `date` and public `source`. A dated source covering the entire period is needed to report an exact total, including zero. Coverage entries store inclusive `start`, `end` and `source` fields. Competitions contribute no learning points. [Competition ledger](../data/competitions.json)', '',
                  (f'Participation in this period · {competition}.' if competition is not None else 'The annual total is unknown. No publicly documented entries were found in this window.'), ''])
    lines.extend('- ' + entry for entry in entries)
    if coverage:
        lines.extend(['', 'Coverage sources · ' + ' · '.join(coverage)])
    return {'data/published-posts.json': registry, 'assets/growth.svg': chart, 'docs/growth.md': '\n'.join(lines).rstrip() + '\n'}, alt, counts
