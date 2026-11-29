"""Compare public GitHub calendars over exactly the same date labels."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
from statistics import median
from urllib.parse import quote


def year_url(login, year):
    return (f'https://github.com/users/{quote(login, safe="")}/contributions'
            f'?from={year}-01-01&to={year}-12-31')


class Calendar(HTMLParser):
    """Read exact accessible counts, independent of ID placement or tooltip order."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tips = {}
        self.tip = None
        self.fragments = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'td' and attrs.get('data-date'):
            cell_id = attrs['id']
            if cell_id in self.cells:
                raise ValueError(f'Duplicate GitHub calendar cell {cell_id}')
            self.cells[cell_id] = date.fromisoformat(attrs['data-date'])
        elif tag == 'tool-tip':
            self.tip = attrs.get('for')
            self.fragments = []

    def handle_data(self, data):
        if self.tip:
            self.fragments.append(data)

    def handle_endtag(self, tag):
        if tag == 'tool-tip' and self.tip:
            if self.tip in self.tips:
                raise ValueError(f'Duplicate GitHub tooltip for {self.tip}')
            self.tips[self.tip] = ''.join(self.fragments).strip()
            self.tip = None

    def counts(self, first, last):
        result = {}
        for cell_id, day in self.cells.items():
            if first <= day <= last:
                tip = self.tips.get(cell_id, '')
                match = re.fullmatch(r'(No|[0-9][0-9,]*) contributions? on .+', tip)
                if not match or day in result:
                    raise ValueError(f'Missing or ambiguous contribution count for {day}')
                result[day] = 0 if match[1] == 'No' else int(match[1].replace(',', ''))
        return result


def calendar_days(login, start, end, read_url):
    """Use the same signed-out, English calendar for every account, including the owner."""
    counts = {}
    for year in range(start.year, end.year + 1):
        page = Calendar()
        page.feed(read_url(year_url(login, year)))
        page.close()
        counts.update(page.counts(max(start, date(year, 1, 1)), min(end, date(year, 12, 31))))
    if len(counts) != (end - start).days + 1:
        raise ValueError(f'Incomplete GitHub calendar for {login} from {start} through {end}')
    return counts


def public_accounts(owner, relation, read_url):
    accounts = {}
    page = 1
    while True:
        url = f'https://api.github.com/users/{quote(owner, safe="")}/{relation}?per_page=100&page={page}'
        batch = json.loads(read_url(url, api=True))
        if not isinstance(batch, list):
            raise ValueError(f'Invalid public {relation} list')
        for account in batch:
            if account['type'] == 'User':
                if account['id'] in accounts:
                    raise ValueError(f'Inconsistent GitHub {relation} pagination')
                accounts[account['id']] = account['login']
        if len(batch) < 100:
            return accounts
        page += 1


def format_median(totals):
    return format(median(totals), ',.1f').removesuffix('.0') if totals else 'N/A'


def distribution_card(owner, owner_total, peers):
    """Plot frequencies of peer accounts. The owner's bin is identified even when empty."""
    bins = [(0, '0'), (1, '1–99'), (100, '100–499'), (500, '500–999'),
            (1000, '1,000–1,999'), (2000, '2,000+')]
    totals = [value for _, value in peers]

    def bin_for(number):
        return max(i for i, (lower, _) in enumerate(bins) if number >= lower)

    counts = [0] * len(bins)
    for total in totals:
        counts[bin_for(total)] += 1
    owner_bin = bin_for(owner_total)
    scale = max([1] + counts)
    mid = format_median(totals)
    title = 'Peer contribution distribution'
    alt = (f'{owner} had {owner_total:,} contributions. The {len(peers)} mutual follows had '
           f'a median of {mid}. Peer accounts by contribution range: '
           + ', '.join(f'{name}: {n}' for (_, name), n in zip(bins, counts)) + '.')
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="464" height="342" viewBox="0 0 464 342" role="img" aria-labelledby="title desc" lang="en">',
        f'<title id="title">{title}</title><desc id="desc">{escape(alt)}</desc>',
        '<rect x="0.5" y="0.5" width="463" height="341" rx="12" fill="#14171c" stroke="#3b4148"/>',
        '<g font-family="system-ui, sans-serif" fill="#f2eae0">',
    ]

    def label(x, y, text, size=18, color='#f2eae0', anchor='start', weight=400):
        elements.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                        f'text-anchor="{anchor}" font-weight="{weight}">{escape(str(text))}</text>')

    label(20, 36, title, 23, weight=650)
    label(20, 65, f'{owner}  {owner_total:,}', 18, '#f1b566', weight=600)
    label(444, 65, f'Peer median  {mid}', 18, anchor='end')
    label(20, 102, 'Contributions', 16, '#b7b4ad')
    label(444, 102, f'Peers (n = {len(peers)})', 16, '#b7b4ad', anchor='end')
    for i, ((_, name), count) in enumerate(zip(bins, counts)):
        y = 133 + i * 32
        color = '#f1b566' if i == owner_bin else '#f2eae0'
        label(20, y, name, 18, color)
        elements.append(f'<rect x="156" y="{y - 12}" width="232" height="10" rx="5" fill="#30363d"/>')
        if count:
            elements.append(f'<rect x="156" y="{y - 12}" width="{232 * count / scale:g}" '
                            'height="10" rx="5" fill="#a5c1c5"/>')
        label(444, y, count, anchor='end')
    label(20, 325, f'Amber range contains {owner}.', 16, '#f1b566')
    elements.append('</g></svg>')
    return '\n'.join(elements) + '\n', alt


def peer_report(owner, owner_days, read_url):
    """Return SVG, alt text, and a Markdown audit table, without writing any files."""
    start, end = min(owner_days), max(owner_days)
    if len(owner_days) != 365 or end - start != timedelta(days=364):
        raise ValueError('Peer comparisons need exactly 365 consecutive calendar dates')
    followers = public_accounts(owner, 'followers', read_url)
    following = public_accounts(owner, 'following', read_url)
    names = []
    for actor_id in followers.keys() & following.keys():
        login = followers[actor_id]
        if login.casefold() != following[actor_id].casefold():
            raise ValueError('Account was renamed during the public roster fetch')
        if login.casefold() != owner.casefold():
            names.append(login)
    names.sort(key=str.casefold)

    def sample(login):
        return login, sum(calendar_days(login, start, end, read_url).values())

    with ThreadPoolExecutor(max_workers=3) as pool:
        peers = sorted(pool.map(sample, names), key=lambda row: (row[1], row[0].casefold()))
    owner_total = sum(owner_days.values())
    svg, alt = distribution_card(owner, owner_total, peers)
    med = format_median([total for _, total in peers])
    doc = [
        '# Public contribution comparison', '',
        f'{start.isoformat()} through {end.isoformat()} inclusive · 365 calendar dates.',
        '',
        f'{owner} recorded {owner_total:,} contributions. The median among the {len(peers)} '
        f'mutual follows was {med}.', '',
        '## Accounts and sources', '',
        '| Account | Group | Calendar total | GitHub source by year |',
        '| --- | --- | ---: | --- |',
    ]
    for login, group, total in [(owner, 'Profile owner', owner_total)] + [(n, 'Mutual follow', v) for n, v in peers]:
        urls = ', '.join(f'[{y}]({year_url(login, y)})' for y in range(start.year, end.year + 1))
        doc.append(f'| [{login}](https://github.com/{login}) | {group} | {total:,} | {urls} |')
    doc.extend([
        '', '## Reading the comparison', '',
        f'- The comparison group contains every public account with GitHub account type `User` '
        f'found in both [{owner}’s followers](https://api.github.com/users/{owner}/followers?per_page=100) '
        f'and [following](https://api.github.com/users/{owner}/following?per_page=100) at refresh time. '
        'Both lists are paginated and matched by numeric account ID. Membership can change.',
        f'- Each range counts peer accounts. {owner} is shown separately and excluded from the '
        'distribution and median. The median is the middle total, or the mean of the two middle totals for an even sample.',
        '- Each total sums the dated cells in the same signed-out GitHub calendar. GitHub assigns '
        'contributions to UTC dates. The latest date can still accrue activity. Annual source pages '
        'also show dates outside this window. A missing day stops the refresh.',
        '- People choose whether to display anonymized private contributions. Different visibility '
        'settings, account ages and workflows affect totals. A mutual follow identifies a social '
        'connection. This convenience sample provides no hiring benchmark or population estimate. '
        '[GitHub contribution rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference) · '
        '[Calendar visibility](https://docs.github.com/en/account-and-profile/concepts/contributions-on-your-profile)',
    ])
    return svg, alt, '\n'.join(doc) + '\n'
