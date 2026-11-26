"""Regenerate the profile cards from xweoze's public GitHub data."""
import json
import os
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

USER = 'xweoze'
ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
INK = '#140E14'
CREAM = '#F5E7CF'
AMBER = '#FFD23E'
ORANGE = '#FA5728'
MUTED = '#DCC8BD'
BORDER = '#6A322E'


def read_url(url, api=False):
    headers = {'User-Agent': 'xweoze-profile', 'Accept-Language': 'en-US'}
    if api:
        headers['Accept'] = 'application/vnd.github+json'
        if os.environ.get('GITHUB_TOKEN'):
            headers['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return response.read().decode('utf-8')


class Calendar(HTMLParser):
    """Join each calendar cell to its accessible, exact contribution count."""

    def __init__(self):
        super().__init__()
        self.dates = {}
        self.counts = {}
        self.tip = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'td' and attrs.get('data-date'):
            self.dates[attrs['id']] = date.fromisoformat(attrs['data-date'])
        elif tag == 'tool-tip':
            self.tip = attrs.get('for')

    def handle_data(self, data):
        if self.tip in self.dates:
            match = re.fullmatch(r'\s*(No|[\d,]+) contributions? on .+\s*', data)
            if match:
                value = match[1]
                self.counts[self.dates[self.tip]] = 0 if value == 'No' else int(value.replace(',', ''))

    def handle_endtag(self, tag):
        if tag == 'tool-tip':
            self.tip = None


def contribution_days(start, end):
    counts = {}
    for year in range(start.year, end.year + 1):
        url = f'https://github.com/users/{USER}/contributions?from={year}-01-01&to={year}-12-31'
        calendar = Calendar()
        calendar.feed(read_url(url))
        counts.update(calendar.counts)
    dates = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    # A changed or partial response must never turn missing dates into zeroes.
    return {day: counts[day] for day in dates}


def public_repositories():
    repos = {}
    page = 1
    while True:
        url = f'https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}'
        batch = json.loads(read_url(url, api=True))
        if not isinstance(batch, list):
            raise ValueError('GitHub did not return a repository list')
        for repo in batch:
            if repo['owner']['login'].lower() == USER and not repo['private']:
                repos[repo['id']] = repo
        if len(batch) < 100:
            return list(repos.values())
        page += 1


def label(x, y, value, size=16, color=CREAM, weight=400, anchor='start'):
    return (f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def card(width, height, title, description, elements):
    elements = '\n  '.join(elements)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc" lang="ko">
  <title id="title">{escape(title)}</title>
  <desc id="desc">{escape(description)}</desc>
  <defs>
    <radialGradient id="light" cx="0.89" cy="-0.15" r="0.98">
      <stop stop-color="#892C26"/><stop offset=".25" stop-color="#6B2324"/><stop offset=".56" stop-color="#391720"/><stop offset="1" stop-color="{INK}"/>
    </radialGradient>
    <linearGradient id="area" x1="0" x2="0" y1="0" y2="1" gradientUnits="objectBoundingBox">
      <stop stop-color="{AMBER}" stop-opacity=".50"/><stop offset=".55" stop-color="{ORANGE}" stop-opacity=".27"/><stop offset="1" stop-color="#892C26" stop-opacity=".10"/>
    </linearGradient>
  </defs>
  <rect x=".75" y=".75" width="{width - 1.5}" height="{height - 1.5}" rx="14" fill="url(#light)" stroke="{BORDER}" stroke-width="1.5"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans CJK KR', sans-serif">
  {elements}
  </g>
</svg>
'''


def contribution_card(days):
    start, end = min(days), max(days)
    monthly = Counter()
    for day, count in sorted(days.items()):
        monthly[(day.year, day.month)] += count
    months = list(monthly)
    total = sum(monthly.values())
    period = f'{start:%Y.%m.%d} – {end:%Y.%m.%d}'
    title = '최근 1년 기여 추이'
    alt = f'{title} · {period} · 기여 {total}건. ' + ', '.join(
        f'{y}년 {m}월 {n}건' for (y, m), n in monthly.items())
    elements = [
        label(30, 41, title, 24, weight=700),
        label(31, 67, f'{period}   ·   월별 합계', 15, MUTED),
        label(930, 41, f'{total:,}건', 29, AMBER, 700, 'end'),
        label(930, 66, '기간 내 총 기여', 14, MUTED, anchor='end'),
    ]
    top, bottom, left, right = 99, 202, 62, 914
    peak = max(monthly.values(), default=0)
    exponent = 10 ** max(0, len(str(peak)) - 2)
    tick_step = max(1, ((peak + 3 * exponent - 1) // (3 * exponent)) * exponent)
    scale = 3 * tick_step
    for n in range(4):
        y = bottom - (bottom - top) * n / 3
        elements.append(f'<path d="M{left} {y:g} H{right}" stroke="#75433D" stroke-opacity=".76" stroke-dasharray="3 5"/>')
        elements.append(label(44, y + 5, n * tick_step, 14, MUTED, anchor='end'))
    points = []
    for i, (year, month) in enumerate(months):
        x = left + (right - left) * i / max(len(months) - 1, 1)
        y = bottom - (bottom - top) * monthly[year, month] / scale
        points.append((x, y))
        tick = f'{str(year)[-2:]}.{month:02}' if i in (0, len(months)-1) or month == 1 else f'{month}월'
        elements.append(label(x, 228, tick, 14, MUTED, anchor='middle'))
    curve = 'M' + ' L'.join(f'{x:g} {y:g}' for x, y in points)
    elements.extend([
        f'<path d="{curve} L{right} {bottom} H{left} Z" fill="url(#area)"/>',
        f'<path d="{curve}" fill="none" stroke="{AMBER}" stroke-width="3" stroke-linejoin="round"/>',
    ])
    for (x, y), n in zip(points, monthly.values()):
        if n:
            elements.append(f'<circle cx="{x:g}" cy="{y:g}" r="4.5" stroke="{AMBER}" stroke-width="2" fill="{INK}"/>')
    if peak:
        i = list(monthly.values()).index(peak)
        x, y = points[i]
        elements.append(label(x, y - 11, f'{peak}건', 14, AMBER, 700, 'middle'))
    return card(960, 250, title, alt, elements), alt


def activity_card(days, repos):
    title = '활동 통계'
    stats = [(sum(n > 0 for n in days.values()), '일', '기여한 날'),
             (max(days.values()), '건', '하루 최다 기여'),
             (len(repos), '개', '공개 저장소')]
    alt = f'{title} · 최근 1년 {stats[0][0]}일 기여, 하루 최다 {stats[1][0]}건. 공개 저장소 {len(repos)}개.'
    elements = [label(25, 40, title, 23, weight=700)]
    for i, (n, unit, metric) in enumerate(stats):
        x = 25 + i * 150
        if i:
            elements.append(f'<path d="M{x - 14} 66 V133" stroke="#892C26" stroke-opacity=".8"/>')
        elements.extend([label(x, 98, f'{n:,}{unit}', 32, AMBER, 700),
                         label(x, 130, metric, 17)])
    elements.append(label(25, 181, '기여는 최근 1년, 저장소는 기준일 현재', 15, MUTED))
    return card(475, 205, title, alt, elements), alt


def language_card(repos):
    title = '주요 언어 비중 · 공개 저장소 수 기준'
    counts = Counter(r['language'] for r in repos if r['language'])
    total = sum(counts.values())
    forks = sum(r['fork'] for r in repos if r['language'])
    ranked = sorted(counts.items(), key=lambda p: (-p[1], p[0]))
    values = ranked[:3]
    if len(ranked) > 3:
        values.append(('기타', sum(n for _, n in ranked[3:])))
    detail = f'주 언어 지정 {total}개(fork {forks}개 포함) · 미지정 {len(repos) - total}개 제외'
    alt = title + '. ' + ', '.join(f'{name} {n}/{total}개' for name, n in ranked) + '. ' + detail
    elements = [label(25, 40, title, 22, weight=700)]
    for i, (name, n) in enumerate(values):
        y = 75 + i * (28 if len(values) == 4 else 31)
        pct = 100 * n / total
        elements.extend([
            label(25, y+5, name, 18, weight=600),
            f'<rect x="145" y="{y-7}" width="165" height="8" rx="4" fill="#583030"/>',
            f'<rect x="145" y="{y-7}" width="{165*n/total:g}" height="8" rx="4" fill="{[AMBER, ORANGE, "#E9A68A", "#F5E7CF"][i]}"/>',
            label(451, y+5, f'{pct:.1f}'.removesuffix('.0') + f'% · {n}개', 16, CREAM, 500, 'end'),
        ])
    if not total:
        elements.append(label(25, 100, '주 언어가 지정된 공개 저장소가 없습니다.', 17))
    elements.append(label(25, 181, detail, 14, MUTED))
    return card(475, 205, title, alt, elements), alt


def write_cards(days, repos):
    contributions, ca = contribution_card(days)
    activity, aa = activity_card(days, repos)
    languages, la = language_card(repos)
    images = f'''<!-- stats:start -->
<p><img src="assets/contributions.svg" width="100%" alt="{escape(ca, quote=True)}"></p>
<p><img src="assets/activity.svg" width="49%" alt="{escape(aa, quote=True)}"> <img src="assets/languages.svg" width="49%" alt="{escape(la, quote=True)}"></p>
<!-- stats:end -->'''
    readme = ROOT / 'README.md'
    current = readme.read_text(encoding='utf-8')
    content, n = re.subn(r'<!-- stats:start -->.*?<!-- stats:end -->', lambda _: images, current, flags=re.S)
    if n != 1:
        raise ValueError('README needs one pair of statistics markers')
    for name, svg in [('contributions', contributions), ('activity', activity), ('languages', languages)]:
        (ROOT / 'assets' / f'{name}.svg').write_text(svg, encoding='utf-8')
    readme.write_text(content, encoding='utf-8')


if __name__ == '__main__':
    today = datetime.now(KST).date()
    write_cards(contribution_days(today - timedelta(days=364), today), public_repositories())
