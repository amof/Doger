"""Pack Lists and Treks in one place: what stands at the left, and the list or Trek shown at the right."""

from collections import Counter
from dataclasses import dataclass, field

from django.db.models import Prefetch, prefetch_related_objects
from django.utils import timezone

from .models import PackListEntry, TrekEntry
from .outings import Outings, Step, changes, steps_of
from .weights import summarize, target_gap

PHOTOS = 5


def _photos(entries):
    """The heaviest Gear Items of these Entries that have a photo, each once."""
    heaviest = sorted(entries, key=lambda e: -e.weight_grams())
    return [i for i in dict.fromkeys(e.gear_item for e in heaviest) if i.image][:PHOTOS]


@dataclass
class ListLine:
    """A Pack List at the left, and all its panel needs."""

    pack_list: object
    entries: list
    outings: Outings
    base: int = field(init=False)
    photos: list = field(init=False)
    face: object = None  # the Gear Item whose photo tells it from the other lists

    def __post_init__(self):
        self.base, self.photos = summarize(self.entries).base, _photos(self.entries)

    @property
    def target(self):
        return target_gap(self.base, self.pack_list.target_base_weight_grams)

    @property
    def order(self):
        """The list of the next Trek first, then the one taken out last; those never used come last."""
        if self.outings.ahead:
            return 0, self.outings.ahead[0].days
        if self.outings.steps:
            return 1, -self.outings.steps[0].trek.start_date.toordinal()
        return 2, 0


@dataclass
class TrekPanel:
    """One Trek: its gear, and what changed since the one before it with the same Pack List."""

    step: Step
    before: Step | None

    def __post_init__(self):
        self.trek = self.step.trek
        prefetch_related_objects([s.trek for s in (self.step, self.before) if s], Prefetch(
            "entries", queryset=TrekEntry.objects.select_related("gear_item__category")))
        self.entries = list(self.trek.entries.all())
        self.photos, self.summary = _photos(self.entries), summarize(self.entries)

    @property
    def ahead(self):
        return Outings([self.step]).ahead

    @property
    def back(self):
        return Outings([self.step]).back

    @property
    def changes(self):
        return changes(self.before.trek.entries.all(), self.entries)


@dataclass
class Overview:
    """Everything a User planned, packed and walked; two queries for the lists and two for the Treks, however many.

    The Entries of a Trek are read only for the one shown (TrekPanel)."""

    user: object
    lists: list = field(init=False)  # ListLines
    outings: Outings = field(init=False)  # every Trek

    def __post_init__(self):
        self.outings = Outings(steps_of(self.user))
        of_list = {}
        for s in self.outings.steps:
            of_list.setdefault(s.trek.source_pack_list_id, []).append(s)
        entries = Prefetch("entries", queryset=PackListEntry.objects.select_related("gear_item__category"))
        self.lists = [ListLine(pl, list(pl.entries.all()), Outings(of_list.get(pl.pk, [])))
                      for pl in self.user.pack_lists.prefetch_related(entries)]
        shared = Counter(pk for line in self.lists for pk in {e.gear_item_id for e in line.entries})
        for line in self.lists:
            line.face = min(line.photos, key=lambda i: shared[i.pk], default=None)
        self.lists.sort(key=lambda line: line.order)

    @property
    def unfiled(self):
        """Treks without a Pack List, from an older Doger or an Archive, or whose list was deleted."""
        return [s.trek for s in self.outings.steps if s.trek.source_pack_list_id is None]

    @property
    def unfiled_ahead(self):
        return any(not t.is_done and not t.has_left for t in self.unfiled)

    @property
    def first_year(self):
        return self.outings.steps[-1].trek.start_date.year if self.outings.steps else None

    @property
    def this_year(self):
        return timezone.localdate().year

    def line(self, pk):
        return next((line for line in self.lists if line.pack_list.pk == pk), None)

    def panel(self, pk):
        """The Trek with this id, or None."""
        steps = self.outings.steps
        at = next((n for n, s in enumerate(steps) if s.trek.pk == pk), None)
        if at is None:
            return None
        source = steps[at].trek.source_pack_list_id
        before = next((s for s in steps[at + 1:] if source and s.trek.source_pack_list_id == source), None)
        return TrekPanel(steps[at], before)

    def having(self, gear_item=None, year=None):
        """The Treks a Gear Item went on, or those of a year."""
        went = None if gear_item is None else set(TrekEntry.objects.filter(gear_item=gear_item)
                                                  .values_list("trek_id", flat=True))
        return Outings([s for s in self.outings.steps if (went is None or s.trek.pk in went)
                        and (year is None or s.trek.start_date.year == year)])
