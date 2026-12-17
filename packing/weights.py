"""Totals of a list of Entries: Base Weight, Worn, Consumable, and Base Weight by Category."""

from dataclasses import dataclass, field

from django.utils.translation import gettext as _


@dataclass
class Summary:
    base: int = 0
    worn: int = 0
    consumable: int = 0
    by_category: list = field(default_factory=list)  # [(Category, grams)], heaviest first

    @property
    def total(self):
        return self.base + self.worn + self.consumable

    def share(self, grams, of=None):
        whole = self.total if of is None else of
        return round(100 * grams / whole) if whole else 0

    @property
    def parts(self):
        return [
            {"key": "base", "label": _("Base Weight"), "grams": self.base, "share": self.share(self.base)},
            {"key": "worn", "label": _("Worn"), "grams": self.worn, "share": self.share(self.worn)},
            {"key": "cons", "label": _("Consumable"), "grams": self.consumable, "share": self.share(self.consumable)},
        ]

    @property
    def category_bars(self):
        heaviest = max((g for _category, g in self.by_category), default=0) or 1
        return [
            {"category": c, "grams": g, "share": self.share(g, self.base), "width": round(100 * g / heaviest, 1)}
            for c, g in self.by_category
        ]


def summarize(entries, weight=lambda e: e.weight_grams()):
    s = Summary()
    per_category = {}
    for e in entries:
        grams = weight(e)
        if e.worn:
            s.worn += grams
        elif e.consumable:
            s.consumable += grams
        else:
            s.base += grams
            category = e.gear_item.category
            per_category[category] = per_category.get(category, 0) + grams
    s.by_category = sorted(per_category.items(), key=lambda kv: (-kv[1], kv[0].position, kv[0].name))
    return s


@dataclass
class TargetGap:
    """Ticket 29: how far Base Weight is from the Pack List's Target Base Weight."""

    target: int
    base: int

    @property
    def to_go(self):
        return max(self.base - self.target, 0)

    @property
    def under(self):
        return max(self.target - self.base, 0)

    @property
    def reached(self):
        return self.base <= self.target


def target_gap(base, target):
    return None if target is None else TargetGap(target=target, base=base)


def group_by_category(entries, categories):
    """[(Category, [entries], grams)] in the User's Category order."""
    groups = []
    for category in categories:
        rows = [e for e in entries if e.gear_item.category_id == category.pk]
        if rows:
            groups.append((category, rows, sum(e.weight_grams() for e in rows)))
    return groups
