"""Build the certificate display from the same inventory used by the growth chart."""

import json
from collections import defaultdict
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit


def asset(root, name):
    """All linked files must exist inside the repository."""
    if not name or Path(name).is_absolute():
        raise ValueError(f"Expected a repository-relative asset: {name!r}")
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Missing or invalid credential asset: {name}")
    return path


def load_certifications(root):
    inventory = json.loads((root / "data/certifications.json").read_text(encoding="utf-8"))
    areas = inventory["areas"]
    area_ids = {item["id"] for item in areas}
    area_titles = {item["title"].strip().casefold() for item in areas}
    if not areas or "" in area_titles or "" in area_ids or len(area_ids) != len(areas) or len(area_titles) != len(areas):
        raise ValueError("Credential fields must have unique nonempty IDs and names")

    for issuer, rule in inventory["level_weights"].items():
        source = urlsplit(rule["source"])
        levels = rule["levels"]
        if not issuer.strip() or source.scheme != "https" or not source.hostname or not levels:
            raise ValueError("Each level scale needs an issuer, official reference and levels")
        if any(not level.strip() or type(points) is not int or points < 1 for level, points in levels.items()):
            raise ValueError(f"Invalid level weight for {issuer}")

    ids, awards, certificates = set(), set(), set()
    for item in inventory["credentials"]:
        required = ("id", "title", "issuer", "level", "certificate", "badge", "area", "earned",
                    "level_source", "badge_source")
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required):
            raise ValueError("Incomplete credential record")
        earned = date.fromisoformat(item["earned"])
        if item["area"] not in area_ids or (item.get("expires") and date.fromisoformat(item["expires"]) < earned):
            raise ValueError(f"Invalid credential field or expiry: {item['id']}")
        for key in ("certificate", "level_source", "badge_source"):
            source = urlsplit(item[key])
            if source.scheme != "https" or not source.hostname:
                raise ValueError(f"Invalid {key} for {item['id']}")

        asset(root, item["badge"])
        certificate = item["certificate"]
        award = (item["issuer"].strip().casefold(), item["title"].strip().casefold())
        if item["id"] in ids or award in awards or certificate in certificates:
            raise ValueError(f"Duplicate credential: {item['id']}")
        ids.add(item["id"])
        awards.add(award)
        certificates.add(certificate)
    return inventory


def render_certifications(inventory: dict, as_of: date) -> str:
    by_area = defaultdict(list)
    for item in inventory["credentials"]:
        if date.fromisoformat(item["earned"]) <= as_of:
            by_area[item["area"]].append(item)

    lines = ["## Certifications", "", "<table>"]
    empty = []
    for area in inventory["areas"]:
        title = escape(area["title"])
        items = by_area[area["id"]]
        if not items:
            empty.append(title)
            continue

        lines.append(f'  <tr><td colspan="2">{title}')
        for item in sorted(items, key=lambda item: (item["earned"], item["id"]), reverse=True):
            name = escape(item["title"])
            certificate = escape(item["certificate"], quote=True)
            badge = quote(item["badge"], safe="/")
            level = escape(item["level"])
            source = escape(item["level_source"], quote=True)
            issued = item["earned"]
            expiry = item.get("expires")
            validity = f" · Expired {expiry}" if expiry and date.fromisoformat(expiry) < as_of else ""
            lines.extend([
                '    <p>',
                f'      <a href="{certificate}"><img align="left" src="{badge}" width="84"'
                f' alt="Verify the {name} credential"></a>',
                f'      <a href="{certificate}">{name}</a><br>',
                f'      <a href="{source}">{level}</a><br>',
                f'      <sub>Issued {issued}{validity}</sub><br clear="left">',
                '    </p>',
            ])
        lines.append("  </td></tr>")

    for index in range(0, len(empty), 2):
        pair = empty[index:index + 2]
        span = ' colspan="2"' if len(pair) == 1 else ""
        lines.append("  <tr>" + "".join(f"<td{span}>{title}</td>" for title in pair) + "</tr>")
    lines.append("</table>")
    if empty:
        lines.extend(["", "<sub>Fields without a badge have no listed credential.</sub>"])
    return "\n".join(lines)
