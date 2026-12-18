"""What differs between two Pack Lists, to see why one is lighter. Read from the left one to the right one.

A Gear Item is the same in both when as many of it are packed, Worn and Consumable: otherwise the weights would
differ and nothing would say why. Differences are in Base Weight, so that those of the Categories add up to the
one of the lists."""

from dataclasses import dataclass, field

from django.utils.translation import gettext as _

from .weights import summarize


@dataclass
class Gap:
    """Grams from the left list to the right one."""

    grams: int

    @property
    def lighter(self):
        return max(-self.grams, 0)

    @property
    def heavier(self):
        return max(self.grams, 0)


@dataclass
class Way:
    """How many of a Gear Item are taken one way: "packed", "worn" or "cons"."""

    key: str
    quantity: int


@dataclass
class Taken:
    """All a list takes of one Gear Item, whatever the number of Entries."""

    item: object
    packed: int = 0
    worn: int = 0
    cons: int = 0

    @property
    def quantity(self):
        return self.packed + self.worn + self.cons

    @property
    def grams(self):
        return self.quantity * self.item.weight_grams

    @property
    def base(self):
        return self.packed * self.item.weight_grams

    @property
    def ways(self):
        return [Way(key, n) for key in ("packed", "worn", "cons") if (n := getattr(self, key))]


@dataclass
class Line:
    """One Gear Item in the two lists; None on the side that does not take it."""

    left: Taken | None
    right: Taken | None

    @property
    def item(self):
        return (self.left or self.right).item

    @property
    def same(self):
        return self.left == self.right

    @property
    def gap(self):
        return Gap((self.right.base if self.right else 0) - (self.left.base if self.left else 0))

    @property
    def counted(self):
        """Whether to say how many: not for one of it on each side."""
        return any(t and t.quantity > 1 for t in (self.left, self.right))

    @property
    def rank(self):
        """What explains most first; then the heaviest, for what is not in Base Weight."""
        return -abs(self.gap.grams), -max(t.grams for t in (self.left, self.right) if t), self.item.name


@dataclass
class Group:
    """A Category in which something differs, with its Base Weight in each list."""

    category: object
    left: int
    right: int
    only_left: list = field(default_factory=list)  # Lines
    only_right: list = field(default_factory=list)
    both: list = field(default_factory=list)  # in both lists, but not as many or not the same way

    @property
    def gap(self):
        return Gap(self.right - self.left)


@dataclass
class Comparison:
    totals: list  # [{"key", "label", "left", "right", "gap"}]: Base Weight, Worn, Consumable, total
    groups: list  # the Category that differs most first
    same: list  # [(Category, [Lines])], in the User's Category order

    @property
    def gap(self):
        return self.totals[0]["gap"]

    @property
    def same_count(self):
        return sum(len(lines) for _category, lines in self.same)


def _taken(entries):
    """{Gear Item id: Taken}"""
    found = {}
    for e in entries:
        taken = found.setdefault(e.gear_item_id, Taken(e.gear_item))
        key = "worn" if e.worn else "cons" if e.consumable else "packed"
        setattr(taken, key, getattr(taken, key) + e.quantity)
    return found


def compare(left_entries, right_entries):
    """The Comparison of two lists of Entries, which come with their Gear Item and its Category."""
    left, right = _taken(left_entries), _taken(right_entries)
    before, after = summarize(left_entries), summarize(right_entries)
    by_category = {}
    for pk in left | right:
        line = Line(left.get(pk), right.get(pk))
        by_category.setdefault(line.item.category, []).append(line)

    old, new = dict(before.by_category), dict(after.by_category)
    groups, same = [], []
    for category, lines in sorted(by_category.items(), key=lambda kv: (kv[0].position, kv[0].name)):
        lines.sort(key=lambda line: line.rank)
        differing = [line for line in lines if not line.same]
        if differing:
            groups.append(Group(
                category=category, left=old.get(category, 0), right=new.get(category, 0),
                only_left=[line for line in differing if not line.right],
                only_right=[line for line in differing if not line.left],
                both=[line for line in differing if line.left and line.right]))
        if len(differing) < len(lines):
            same.append((category, [line for line in lines if line.same]))
    groups.sort(key=lambda g: -abs(g.gap.grams))

    totals = [{"key": p["key"], "label": p["label"], "left": p["grams"], "right": q["grams"]}
              for p, q in zip(before.parts, after.parts, strict=True)]
    totals.append({"key": "total", "label": _("Total pack weight"), "left": before.total, "right": after.total})
    for t in totals:
        t["gap"] = Gap(t["right"] - t["left"])
    return Comparison(totals=totals, groups=groups, same=same)
