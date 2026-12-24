"""What the Gear page shows: which Gear Items, in which order, and what they add up to."""

import unicodedata
from dataclasses import dataclass, field, replace
from decimal import Decimal
from urllib.parse import urlencode

from django.utils.translation import gettext as _

from doger.names import folded
from doger.params import int_param

from packing.places import pack_lists_holding
from packing.usage import usage_by_gear_item

from .models import GearItem, normalise_label

OWNED, WISHLIST, RETIRED = GearItem.Status.OWNED, GearItem.Status.WISHLIST, GearItem.Status.RETIRED
# What the page opens on: the gear a User has or may have soon. Retired gear is shown only when asked for.
CURRENT = "current"
STATUSES = (CURRENT, OWNED, WISHLIST, RETIRED)
VIEWS = ("grid", "list")

# Each with its most useful end first; "-weight" is the other way round.
SORTS = {
    "category": lambda i: (i.category.position, i.category.name),
    "weight": lambda i: -i.total_weight_grams,
    "name": lambda i: 0,  # names decide between equals, in every order
    "nights": lambda i: -(i.usage.nights if i.usage else 0),
    "price": lambda i: -(i.price if i.price is not None else -1),
    "age": lambda i: -(i.age if i.age is not None else -1),
}


def plain(text):
    """As compared in a search: neither case nor accents count, so "rechaud" finds "Réchaud"."""
    return "".join(c for c in unicodedata.normalize("NFD", folded(text)) if not unicodedata.combining(c))


@dataclass(frozen=True)
class Filters:
    """What a User asked to see; as an address, only what differs from the page as it opens."""

    status: str = CURRENT
    q: str = ""
    category: int | None = None
    label: str = ""
    sort: str = "category"

    @classmethod
    def read(cls, data):
        status, sort = data.get("status", CURRENT), data.get("sort", "category")
        return cls(
            status=status if status in STATUSES else CURRENT,
            q=data.get("q", "").strip(),
            category=int_param(data.get("category")),
            label=normalise_label(data.get("label", "")),
            sort=sort if sort.removeprefix("-") in SORTS and sort != "-category" else "category",
        )

    def params(self):
        return {name: value for name, value in vars(self).items() if value != getattr(Filters, name)}

    def link(self, **changes):
        """The address of the page with these changes, from the page itself."""
        return "?" + urlencode(replace(self, **changes).params())

    @property
    def key(self):
        return self.sort.removeprefix("-")

    @property
    def flat(self):
        """The Wishlist and Retired gear are short: one grid, where each card names its Category."""
        return self.status in (WISHLIST, RETIRED)

    @property
    def by_category(self):
        """Whether the page has a part per Category, to jump to."""
        return self.key == "category" and not self.flat

    def keeps_status(self, item):
        return item.status != RETIRED if self.status == CURRENT else item.status == self.status

    def keeps(self, item, *, status=True, category=True):
        return (
            (not status or self.keeps_status(item))
            and (not category or self.category is None or item.category_id == self.category)
            and (not self.label or any(lb.name == self.label for lb in item.labels.all()))
            and (not self.q or plain(self.q) in plain(
                " ".join([item.name, item.brand, item.notes, *(lb.name for lb in item.labels.all())])))
        )


def gear_of(user):
    """Every Gear Item of a User by name, with its Usage and the number of Pack Lists it is in."""
    usage, lists = usage_by_gear_item(user), pack_lists_holding(user)
    items = list(user.gear_items.select_related("category", "replaces").prefetch_related("labels"))
    for i in items:
        i.usage, i.list_count = usage.get(i.pk), lists.get(i.pk, 0)
    return sorted(items, key=lambda i: folded(i.name))


def total_weight(items):
    return sum(i.total_weight_grams for i in items)


def total_price(items):
    return sum(((i.price or Decimal(0)) * i.quantity_owned for i in items), Decimal(0))


@dataclass
class Group:
    """The Gear Items of one Category, or all of them when the page is not sorted by Category."""

    category: object
    items: list

    @property
    def solid(self):
        """What weighs: a wish is not in the pack yet."""
        return [i for i in self.items if i.status != WISHLIST]

    @property
    def wishes(self):
        return len(self.items) - len(self.solid)

    @property
    def weight_grams(self):
        return total_weight(self.solid)


@dataclass
class CategoryLine:
    category: object
    count: int
    weight_grams: int
    share: float  # of the heaviest one, in percent
    link: str


@dataclass
class Overview:
    """What the gear shown adds up to."""

    title: str
    items: list  # those that count: what is Owned, unless the page shows only wishes or only Retired gear
    lines: list
    wishes: list

    @property
    def weight_grams(self):
        return total_weight(self.items)

    @property
    def price(self):
        return total_price(self.items)

    @property
    def average_age(self):
        ages = [i.age for i in self.items if i.status == OWNED and i.age is not None]
        return round(sum(ages) / len(ages)) if ages else None

    @property
    def wishes_price(self):
        return total_price(self.wishes)

    @property
    def wishes_save(self):
        return sum(i.lighter_by for i in self.wishes)


@dataclass
class Inventory:
    """The Gear page of one User, as filtered."""

    user: object
    filters: Filters
    everything: list = field(init=False)
    shown: list = field(init=False)

    def __post_init__(self):
        self.everything = gear_of(self.user)
        # Within a Category, wishes come after what is there.
        items = [i for i in self.everything if self.filters.keeps(i)]
        items.sort(key=lambda i: i.status == WISHLIST and self.filters.key == "category")
        items.sort(key=SORTS[self.filters.key])
        if self.filters.sort.startswith("-"):
            items.reverse()
        self.shown = items

    @property
    def groups(self):
        if not self.shown:
            return []
        if not self.filters.by_category:
            return [Group(None, self.shown)]
        groups = []
        for i in self.shown:
            if not groups or groups[-1].category != i.category:
                groups.append(Group(i.category, []))
            groups[-1].items.append(i)
        return groups

    @property
    def tabs(self):
        count = {s: sum(1 for i in self.everything if i.status == s) for s in GearItem.Status.values}
        names = [(CURRENT, _("All"), count[OWNED] + count[WISHLIST])]
        names += [(value, name, count[value]) for value, name in GearItem.Status.choices]
        return [{"value": value, "label": name, "count": n, "link": self.filters.link(status=value, category=None)}
                for value, name, n in names]

    @property
    def sorts(self):
        names = {"category": _("By Category"), "weight": _("Heaviest first"), "name": _("By name"),
                 "nights": _("Most used"), "price": _("Most expensive"), "age": _("Oldest first")}
        return [{"value": key, "label": name, "link": self.filters.link(sort=key), "chosen": key == self.filters.key}
                for key, name in names.items()]

    @property
    def columns(self):
        """The headings of the list, each sorting by it; once more turns the order round."""
        names = [("name", _("Gear Item"), ""), ("category", _("Category"), "hide-md"), ("age", _("Age"), "r hide-sm"),
                 ("nights", _("Usage"), "r hide-sm"), ("price", _("Price"), "r hide-sm"), ("weight", _("Weight"), "r")]
        f = self.filters
        return [{"label": name, "class": css, "link": f.link(sort=f"-{key}" if f.sort == key != "category" else key),
                 "order": None if f.key != key else "descending" if f.sort == f"-{key}" else "ascending"}
                for key, name, css in names]

    @property
    def labels(self):
        f = self.filters
        return [{"name": lb.name, "chosen": lb.name == f.label, "link": f.link(label="" if lb.name == f.label else lb.name)}
                for lb in self.user.labels.all()]

    @property
    def any_label_link(self):
        return self.filters.link(label="")

    @property
    def retired_link(self):
        return self.filters.link(status=RETIRED, category=None)

    @property
    def wishlist_link(self):
        return self.filters.link(status=WISHLIST, category=None)

    @property
    def retired_matches(self):
        """How many Retired Gear Items a search would also find."""
        if not self.filters.q or self.filters.status == RETIRED:
            return 0
        return sum(1 for i in self.everything if i.status == RETIRED and self.filters.keeps(i, status=False))

    @property
    def overview(self):
        f = self.filters
        items = [i for i in self.everything if f.keeps(i, category=not f.flat)]
        counted = items if f.flat else [i for i in items if i.status == OWNED]
        lines = {}
        for i in items:
            lines.setdefault(i.category, []).append(i)
        weights = {c: total_weight(i for i in counted if i.category_id == c.pk) for c in lines}
        heaviest = max(weights.values(), default=0) or 1
        if f.q or f.label or (f.category and not f.flat):
            title = _("Matching gear")
        else:
            title = {WISHLIST: _("On your Wishlist"), RETIRED: _("Retired")}.get(f.status, _("Everything you own"))
        return Overview(
            title=title, items=counted, wishes=[] if f.flat else [i for i in items if i.status == WISHLIST],
            lines=[CategoryLine(c, len(lines[c]), weights[c], 100 * weights[c] / heaviest, self._category_link(c))
                   for c in sorted(lines, key=lambda c: (c.position, c.name))],
        )

    def _category_link(self, category):
        """To a Category's part of the page; where there are no parts, it filters."""
        if self.filters.flat:
            return self.filters.link(category=None if self.filters.category == category.pk else category.pk)
        anchor = f"#shelf-{category.pk}"
        return anchor if self.filters.by_category else self.filters.link(sort="category") + anchor


@dataclass
class Selection:
    """The Gear Items a User picked, to see or change together; some may not be shown any more."""

    inventory: Inventory
    items: list

    @classmethod
    def read(cls, inventory, text):
        """From ids written as "3,5,8"; those of someone else's gear are left out."""
        wanted = {int_param(pk) for pk in (text or "").split(",")}
        return cls(inventory, [i for i in inventory.everything if i.pk in wanted])

    def __bool__(self):
        return bool(self.items)

    @property
    def ids(self):
        return ",".join(str(i.pk) for i in self.items)

    @property
    def one(self):
        return self.items[0] if len(self.items) == 1 else None

    @property
    def weight_grams(self):
        return total_weight(self.items)

    @property
    def hidden(self):
        return sum(1 for i in self.items if not self.inventory.filters.keeps(i))

    @property
    def category_id(self):
        """The one they share, if any."""
        found = {i.category_id for i in self.items}
        return found.pop() if len(found) == 1 else None

    @property
    def status(self):
        found = {i.status for i in self.items}
        return found.pop() if len(found) == 1 else None

    @property
    def labels(self):
        """Each Label of the User, and whether all, some or none of these carry it."""
        lines = []
        for label in self.inventory.user.labels.all():
            n = sum(1 for i in self.items if label in i.labels.all())
            lines.append({"name": label.name, "count": n, "checked": "true" if n == len(self.items) else "mixed" if n else "false"})
        return lines
