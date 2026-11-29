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
        if "certificate_image" in item:
            asset(root, item["certificate_image"])
        certificate = item["certificate"]
        award = (item["issuer"].strip().casefold(), item["title"].strip().casefold())
        if item["id"] in ids or award in awards or certificate in certificates:
            raise ValueError(f"Duplicate credential: {item['id']}")
        ids.add(item["id"])
        awards.add(award)
        certificates.add(certificate)
    return inventory


WRAP_POINTS = {
    "Security": "Se&shy;cu&shy;rity",
    "Programming": "Pro&shy;gram&shy;ming",
    "Hardware": "Hard&shy;ware",
    "Computer": "Com&shy;puter",
    "Architecture": "Ar&shy;chi&shy;tec&shy;ture",
    "Operating": "Op&shy;er&shy;at&shy;ing",
    "Systems": "Sys&shy;tems",
    "Networking": "Net&shy;work&shy;ing",
}


def render_certifications(inventory: dict, as_of: date) -> str:
    by_area = defaultdict(list)
    for item in inventory["credentials"]:
        if date.fromisoformat(item["earned"]) <= as_of:
            by_area[item["area"]].append(item)

    lines = ["## Certifications", "", "<table>"]
    areas = inventory["areas"]
    for start in range(0, len(areas), 3):
        lines.append("  <tr>")
        row = areas[start:start + 3]
        for area in row:
            title = escape(area.get("display_title", area["title"]))
            # GitHub strips CSS and <wbr>. Optional hyphens keep the three columns
            # inside its narrow mobile README container and stay hidden at full width.
            for word, breaks in WRAP_POINTS.items():
                title = title.replace(word, breaks)
            lines.append(f'    <td width="280" height="150" valign="top"><strong>{title}</strong>')
            items = sorted(by_area[area["id"]], key=lambda item: (item["earned"], item["id"]), reverse=True)
            width = "44%" if len(items) > 1 else "84"
            for offset in range(0, len(items), 2):
                lines.append("      <br>")
                for item in items[offset:offset + 2]:
                    target = item["certificate"]
                    if "certificate_image" in item:
                        path = quote(item["certificate_image"], safe="/")
                        target = f"https://raw.githubusercontent.com/xweoze/xweoze/main/{path}"
                    badge = quote(item["badge"], safe="/")
                    name = escape(item["title"], quote=True)
                    lines.append(f'      <a href="{escape(target, quote=True)}"><img src="{badge}"'
                                 f' width="{width}" alt="{name}"></a>')
            lines.append("    </td>")
        lines.extend('    <td width="280" height="150"></td>' for _ in range(3 - len(row)))
        lines.append("  </tr>")
    lines.append("</table>")
    return "\n".join(lines)
