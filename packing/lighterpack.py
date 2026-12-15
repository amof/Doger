"""Ticket 17: read a LighterPack list (CSV export) and match it to a User's gear."""

import csv
import difflib
import io
import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation

from gear import units as u

EXPECTED = ["item name", "category", "desc", "qty", "weight", "unit", "url", "price", "worn", "consumable"]
UNIT_GRAMS = {
    "gram": Decimal(1), "grams": Decimal(1), "g": Decimal(1),
    "kilogram": Decimal(1000), "kilograms": Decimal(1000), "kg": Decimal(1000),
    "ounce": u.GRAMS_PER_OUNCE, "ounces": u.GRAMS_PER_OUNCE, "oz": u.GRAMS_PER_OUNCE,
    "pound": u.GRAMS_PER_OUNCE * 16, "pounds": u.GRAMS_PER_OUNCE * 16, "lb": u.GRAMS_PER_OUNCE * 16, "lbs": u.GRAMS_PER_OUNCE * 16,
}
SHARE_LINK = re.compile(r"^https?://(?:www\.)?lighterpack\.com/(?:r|csv)/([A-Za-z0-9_-]+)/?$")


class ImportError_(ValueError):
    """Shown to the User."""


@dataclass
class Row:
    name: str
    category: str
    desc: str
    qty: int
    grams: int
    original: str  # weight as written in LighterPack, e.g. "23 oz"
    url: str
    price: str
    worn: bool
    consumable: bool


def csv_url(share_link):
    m = SHARE_LINK.match(share_link.strip())
    if not m:
        raise ImportError_("Paste a LighterPack share link, like https://lighterpack.com/r/abc123.")
    return f"https://lighterpack.com/csv/{m.group(1)}"


def _number(text, default=Decimal(0)):
    try:
        return Decimal(str(text).strip().replace(",", ".")) if str(text).strip() else default
    except InvalidOperation:
        return default


def parse(data):
    text = data.decode("utf-8-sig", errors="replace") if isinstance(data, bytes) else data
    reader = csv.reader(io.StringIO(text))
    header = [h.strip().lower() for h in next(reader, [])]
    if header[:len(EXPECTED)] != EXPECTED:
        raise ImportError_("This is not a LighterPack CSV export (its columns are different).")
    rows = []
    for raw in reader:
        if not any(cell.strip() for cell in raw):
            continue
        cells = dict(zip(EXPECTED, (c.strip() for c in raw + [""] * len(EXPECTED))))
        if not cells["item name"]:
            continue
        unit = cells["unit"].lower() or "gram"
        factor = UNIT_GRAMS.get(unit)
        if factor is None:
            raise ImportError_(f"Unknown weight unit “{cells['unit']}” for {cells['item name']}.")
        weight = _number(cells["weight"])
        qty = int(_number(cells["qty"], Decimal(1))) or 1
        rows.append(Row(
            name=cells["item name"][:150], category=(cells["category"] or "Misc")[:80], desc=cells["desc"][:150],
            qty=max(qty, 1), grams=int((weight * factor).quantize(Decimal(1))),
            original=f"{weight.normalize():f} {unit}", url=cells["url"][:500],
            price=str(_number(cells["price"])) if cells["price"] else "",
            worn=bool(cells["worn"]), consumable=bool(cells["consumable"]) and not bool(cells["worn"]),
        ))
    if not rows:
        raise ImportError_("This LighterPack list has no items.")
    return rows


def as_session(rows):
    return [asdict(r) for r in rows]


def match(rows, items):
    """For each row: the Gear Item with the same name (ignoring case, with or without the brand), and a similar one."""
    by_name = {}
    for item in items:
        by_name.setdefault(item.name.strip().lower(), item)
        if item.brand:
            by_name.setdefault(f"{item.brand} {item.name}".strip().lower(), item)
    names = list(by_name)
    out = []
    for row in rows:
        key = row["name"].strip().lower()
        exact = by_name.get(key)
        similar = None
        if not exact:
            close = difflib.get_close_matches(key, names, n=1, cutoff=0.8)
            similar = by_name[close[0]] if close else None
        out.append((exact, similar))
    return out
