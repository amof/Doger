"""A Pack List is the reference a User keeps improving; a Trek is one time they took it out (see contents.py).
From both come the story of a list (how it evolved) and its outings: what is ahead, what to close, the past by year."""

import datetime
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Trek, TrekEntry
from .weights import summarize


@dataclass
class Changes:
    """What differs between the gear of two outings, or of the last outing and the list now."""

    added: list = field(default_factory=list)  # Gear Items
    removed: list = field(default_factory=list)

    def __bool__(self):
        return bool(self.added or self.removed)


def changes(before, after):
    old, new = ({e.gear_item_id: e.gear_item for e in entries} for entries in (before, after))
    return Changes(added=[i for pk, i in new.items() if pk not in old],
                   removed=[i for pk, i in old.items() if pk not in new])


@dataclass
class Step:
    """One line of a Pack List's story: a Trek, or the list as it is now (no Trek)."""

    trek: object
    base: int
    changes: Changes | None = None  # since the Trek before; None for the first one
    difference: int = 0  # grams of Base Weight since the Trek before
    since: object = None  # the Trek before
    packed: int = 0
    total: int = 0

    @property
    def state(self):
        """"ahead", "back" (it left, and is to mark Done) or "done"."""
        return "done" if self.trek.is_done else "back" if self.trek.has_left else "ahead"

    @property
    def days(self):
        """Until it starts."""
        return (self.trek.start_date - timezone.localdate()).days

    @property
    def lighter(self):
        return max(-self.difference, 0)

    @property
    def heavier(self):
        return max(self.difference, 0)


def steps_of(user):
    """Every Trek of a User on its own, the latest first. SQL adds up their Entries, as TrekEntry.weight_grams() and
    summarize() do: reading those of years of Treks takes far longer than the page that shows them."""
    grams = F("quantity") * Coalesce("frozen_weight_grams", "gear_item__weight_grams")
    totals = {row.pop("trek_id"): row for row in
              TrekEntry.objects.filter(trek__owner=user).order_by().values("trek_id").annotate(
                  base=Sum(grams, filter=Q(worn=False, consumable=False), default=0),
                  packed=Count("pk", filter=Q(packed=True)), total=Count("pk"))}
    return [Step(trek=t, **totals.get(t.pk, {"base": 0})) for t in user.treks.select_related("source_pack_list")]


@dataclass
class Version:
    """Treks in a row that carried the same gear: the history grows when the list changes, not with every Trek."""

    steps: list  # the latest first
    opening: Step  # the earliest, which says what changed since the Version before

    @property
    def latest(self):
        return self.steps[0]

    @property
    def others(self):
        return self.steps[1:]


RECENT = 3  # Versions shown on the list's page; the older ones are folded


@dataclass
class Story:
    planned: list  # Steps that still follow the list, the next one first
    now: Step
    gone: list  # Steps that kept their own contents, the latest first

    @property
    def versions(self):
        """The latest first. A Trek still to mark Done stands alone, so that it is not overlooked."""
        found = []
        for s in reversed(self.gone):
            last = found[-1].latest if found else None
            if last and not s.changes and not s.difference and s.trek.is_done and last.trek.is_done:
                found[-1].steps.insert(0, s)
            else:
                found.append(Version(steps=[s], opening=s))
        return found[::-1]

    @property
    def recent(self):
        return self.versions[:RECENT]

    @property
    def older(self):
        return self.versions[RECENT:]

    @property
    def older_treks(self):
        return sum(len(v.steps) for v in self.older)


def story(entries, treks):
    """A Pack List's Treks around the list as it is now. treks come with their Entries prefetched."""
    planned, gone, before, before_entries = [], [], None, None

    def step(trek, rows):
        s = Step(trek=trek, base=summarize(rows).base, packed=sum(1 for e in rows if getattr(e, "packed", False)),
                 total=len(rows))
        if before is not None:
            s.since, s.changes, s.difference = before.trek, changes(before_entries, rows), s.base - before.base
        return s

    for trek in sorted(treks, key=lambda t: (t.start_date, t.pk)):
        rows = list(trek.entries.all())
        if trek.follows_list:
            planned.append(Step(trek=trek, base=summarize(rows).base, total=len(rows),
                                packed=sum(1 for e in rows if e.packed)))
        else:
            s = step(trek, rows)
            gone.append(s)
            before, before_entries = s, rows
    return Story(planned=planned, now=step(None, entries), gone=gone[::-1])


# ---------- the outings of a list, or all of them ----------

@dataclass
class Year:
    year: int
    steps: list = field(default_factory=list)  # the latest first

    @property
    def nights(self):
        return sum(s.trek.nights for s in self.steps)

    @property
    def km(self):
        return sum((s.trek.distance_km for s in self.steps if s.trek.distance_km is not None), Decimal(0))


@dataclass
class Outings:
    """Treks to go through: those that ask for something first, then the past."""

    steps: list  # the latest first

    @property
    def ahead(self):
        """The next one to leave first."""
        return [s for s in reversed(self.steps) if s.state == "ahead"]

    @property
    def back(self):
        return [s for s in self.steps if s.state == "back"]

    @property
    def done(self):
        return [s for s in self.steps if s.state == "done"]

    @property
    def years(self):
        years = {}
        for s in self.done:
            years.setdefault(s.trek.start_date.year, Year(s.trek.start_date.year)).steps.append(s)
        return list(years.values())

    @property
    def nights(self):
        return sum(y.nights for y in self.years)

    @property
    def km(self):
        return sum((y.km for y in self.years), Decimal(0))

    @property
    def latest(self):
        """The few to have at hand: all that ask for something, then the latest ones."""
        waiting = self.ahead + self.back
        return waiting + self.done[:max(LATEST - len(waiting), 1)]


LATEST = 4


# ---------- the Trek to keep at hand ----------

SOON = datetime.timedelta(days=30)


@dataclass
class AtHand:
    trek: object
    days: int  # until it starts; 0 or less once it is under way


def trek_at_hand(user):
    """The Trek under way, else the next one when it starts within 30 days."""
    today = timezone.localdate()
    trek = (user.treks.filter(status=Trek.Status.PLANNED, end_date__gte=today, start_date__lte=today + SOON)
            .order_by("start_date", "pk").first())
    return AtHand(trek, (trek.start_date - today).days) if trek else None
