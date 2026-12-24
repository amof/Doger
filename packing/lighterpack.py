"""Tickets 17 and 20: read a LighterPack list (a CSV export), match it to a User's gear and import it as a new Pack
List; write one."""

import csv
import difflib
import io
import re
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction
from django.utils.translation import gettext as _

from doger import units as u
from doger.names import folded
from gear.categories import Categories
from gear.models import Category, GearItem, fallback_category_name

from . import contents
from .models import MAX_QUANTITY, PackList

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
        raise ImportError_(_("Paste a LighterPack share link, like https://lighterpack.com/r/abc123."))
    return f"https://lighterpack.com/csv/{m.group(1)}"


# Prices are stored with 9 digits, 2 of them decimals; no weight, count or price in a gear list comes near.
MAX_NUMBER = Decimal("9999999.99")


def _number(text, default=Decimal(0)):
    """The number in a cell, or the default when it is empty, not a number, negative or too large to be real."""
    text = str(text).strip().replace(",", ".")
    if not text:
        return default
    try:
        value = Decimal(text)
    except InvalidOperation:
        return default
    return value if value.is_finite() and 0 <= value <= MAX_NUMBER else default


MAX_DESCRIPTION = 5000  # characters; it goes to the Notes of the Gear Item


# A cell starting with one of these is run as a formula by spreadsheets; text Users typed could start so.
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _text_cell(text):
    """For the export: a leading apostrophe makes a spreadsheet show such text as it is."""
    return "'" + text if text.startswith(_FORMULA) else text


def _from_text_cell(text):
    """For the import: the apostrophe _text_cell added, taken off again."""
    return text[1:] if text.startswith("'") and text[1:].startswith(_FORMULA) else text


def parse(data):
    text = data.decode("utf-8-sig", errors="replace") if isinstance(data, bytes) else data
    try:
        lines = list(csv.reader(io.StringIO(text, newline=None)))  # whatever its line ends
    except csv.Error:  # not a list of gear, such as a cell larger than csv reads
        lines = []
    header = [h.strip().lower() for h in lines[0]] if lines else []
    if header[:len(EXPECTED)] != EXPECTED:
        raise ImportError_(_("This is not a LighterPack CSV export (its columns are different)."))
    rows = []
    for raw in lines[1:]:
        if not any(cell.strip() for cell in raw):
            continue
        # Missing cells count as empty; cells past the expected columns are left out.
        cells = dict(zip(EXPECTED, (_from_text_cell(c.strip()) for c in raw + [""] * len(EXPECTED)), strict=False))
        if not cells["item name"]:
            continue
        unit = cells["unit"].lower() or "gram"
        factor = UNIT_GRAMS.get(unit)
        if factor is None:
            raise ImportError_(_("Unknown weight unit “%(unit)s” for %(name)s.")
                               % {"unit": cells["unit"], "name": cells["item name"]})
        weight = _number(cells["weight"])
        qty = int(_number(cells["qty"], Decimal(1))) or 1
        price = _number(cells["price"], None)
        rows.append(Row(
            name=cells["item name"][:150], category=(cells["category"] or fallback_category_name())[:80], desc=cells["desc"][:MAX_DESCRIPTION],
            qty=min(max(qty, 1), MAX_QUANTITY), grams=int((weight * factor).quantize(Decimal(1))),
            original=f"{weight.normalize():f} {unit}", url=cells["url"][:500],
            price=str(price) if price is not None else "",
            worn=bool(cells["worn"]), consumable=bool(cells["consumable"]) and not bool(cells["worn"]),
        ))
    if not rows:
        raise ImportError_(_("This LighterPack list has no items."))
    return rows


def write(entries, categories):
    """Ticket 20: a LighterPack CSV of a Pack List's or Trek's Entries, in the User's Category order, weights in grams.

    A Done Trek's Entries carry their frozen weight, so the file shows what was actually carried.
    """
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["Item Name", "Category", "desc", "qty", "weight", "unit", "url", "price", "worn", "consumable"])
    order = {c.pk: i for i, c in enumerate(categories)}
    for e in sorted(entries, key=lambda e: (order.get(e.gear_item.category_id, len(order)), e.pk)):
        item = e.gear_item
        frozen = getattr(e, "frozen_weight_grams", None)
        writer.writerow([
            _text_cell(item.name), _text_cell(str(item.category)), _text_cell(item.brand), e.quantity,
            item.weight_grams if frozen is None else frozen, "gram", _text_cell(item.product_url),
            f"{item.price:f}" if item.price is not None else "",
            "Worn" if e.worn else "", "Consumable" if e.consumable else "",
        ])
    return out.getvalue()


def as_session(rows):
    return [asdict(r) for r in rows]


def from_session(data):
    return [Row(**r) for r in data]


# ---------- import ----------

# What to do with a Row; or the id of the Gear Item to take for it.
NEW, SKIP = "new", "skip"


@dataclass
class Suggestion:
    """A Row, and what Doger proposes to do with it."""

    row: Row
    exact: GearItem | None  # the User's own of the same name, which it takes by default
    similar: GearItem | None  # one to look at, when there is no exact one

    @property
    def default(self):
        return self.exact.pk if self.exact else NEW

    @property
    def weight_differs(self):
        return bool(self.exact and abs(self.exact.weight_grams - self.row.grams) > 2)


@dataclass
class TheirCategory:
    """A Category of the LighterPack list."""

    name: str
    match: Category | None  # the User's own of the same name
    count: int = 0  # Rows


@dataclass
class Review:
    """A LighterPack list beside a User's gear, before it is imported."""

    user: object
    rows: list  # Suggestions, in the order of the list
    categories: list  # TheirCategories, in the order of the list


@dataclass
class Imported:
    pack_list: PackList
    linked: int = 0
    new: int = 0
    skipped: int = 0
    categories: list = field(default_factory=list)  # those added for it


def _available(user):
    return user.gear_items.exclude(status=GearItem.Status.RETIRED)


def review(user, rows):
    own, theirs = Categories(user), {}
    for row in rows:
        theirs.setdefault(row.category, TheirCategory(row.category, own.find(row.category))).count += 1
    return Review(user=user, categories=list(theirs.values()),
                  rows=[Suggestion(row, exact, similar) for row, (exact, similar)
                        in zip(rows, match(rows, _available(user)), strict=True)])


@transaction.atomic
def import_list(reviewed, name, actions=None, categories=None):
    """Make a Pack List of what review() returned, as the User decided; what they left open goes as it suggests.

    actions: {the place of a Row: NEW, SKIP, or the id of a Gear Item}; one the User does not have, or that is
    Retired by now, makes a new Gear Item. categories: {the name of a Category in LighterPack: the id of the User's
    own for its new Gear Items}; without one, the Category of that name, added if there is none.
    """
    user, actions, categories = reviewed.user, actions or {}, categories or {}
    available, own = {i.pk: i for i in _available(user)}, Categories(user)
    chosen = {c.pk: c for c in user.categories.all()}
    done = Imported(PackList.objects.create(owner=user, name=name[:120]))
    lines = []
    for place, suggestion in enumerate(reviewed.rows):
        row, action = suggestion.row, actions.get(place, suggestion.default)
        if action == SKIP:
            done.skipped += 1
            continue
        item = available.get(action)
        if item:
            done.linked += 1
        else:
            category = chosen.get(categories.get(row.category)) or own.find_or_add(row.category)
            item = _new_gear_item(user, row, category)
            done.new += 1
        lines.append(contents.Line(item, row.qty, row.worn, row.consumable))
    contents.add(done.pack_list, lines)
    done.categories = own.added
    return done


def _new_gear_item(user, row, category):
    try:
        URLValidator(schemes=["http", "https"])(row.url)
        product_url = row.url
    except ValidationError:
        product_url = ""
    return GearItem.objects.create(
        owner=user, category=category, name=row.name, notes=row.desc, weight_grams=row.grams, quantity_owned=row.qty,
        product_url=product_url, price=Decimal(row.price) if row.price else None)


def match(rows, items):
    """For each Row: the Gear Item with the same name (ignoring case, with or without the brand), and a similar one."""
    by_name = {}
    for item in items:
        by_name.setdefault(folded(item.name.strip()), item)
        if item.brand:
            by_name.setdefault(folded(f"{item.brand} {item.name}".strip()), item)
    names = list(by_name)
    out = []
    for row in rows:
        key = folded(row.name.strip())
        exact = by_name.get(key)
        similar = None
        if not exact:
            close = difflib.get_close_matches(key, names, n=1, cutoff=0.8)
            similar = by_name[close[0]] if close else None
        out.append((exact, similar))
    return out
