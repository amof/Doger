"""A Pack List is the reference a User keeps improving; a Trek is one time they took it out.

Until the day after it starts, a Trek shows its Pack List as it is: its Entries are kept equal to the list's
(follow), by signals.py when the list changes. From then on it keeps what it had, whatever becomes of the list.
From both come the story of a list (how it evolved) and its outings: what is ahead, what to close, the past by year."""

import datetime
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from gear.models import GearItem

from .models import PackListEntry, Trek, TrekEntry
from .weights import summarize


def _line(e):
    return e.gear_item_id, e.quantity, e.worn, e.consumable


def _listed(trek):
    """The Entries of a Trek's Pack List; Retired gear stays home."""
    return list(PackListEntry.objects.filter(pack_list_id=trek.source_pack_list_id)
                .exclude(gear_item__status=GearItem.Status.RETIRED))


def same_contents(trek):
    """Whether a Trek holds what its Pack List does, whatever is Retired."""
    own = trek.entries.exclude(gear_item__status=GearItem.Status.RETIRED)
    return Counter(map(_line, own)) == Counter(map(_line, _listed(trek)))


def _take(entries, wanted):
    """Remove and return the first of these Entries that matches."""
    found = next((e for e in entries if wanted(e)), None)
    if found:
        entries.remove(found)
    return found


def follow(trek):
    """Make a Trek's Entries those of its Pack List, keeping what is ticked as packed."""
    left, listed = list(trek.entries.all()), _listed(trek)
    if Counter(map(_line, left)) == Counter(map(_line, listed)):
        return  # most often: opening a Trek then takes no write lock
    with transaction.atomic():
        unmatched = []
        for e in listed:  # the same line first, so that socks worn and socks packed keep their own tick
            same = _take(left, lambda t, e=e: (t.gear_item_id, t.worn, t.consumable) == (e.gear_item_id, e.worn, e.consumable))
            if same is None:
                unmatched.append(e)
            elif same.quantity != e.quantity:
                same.quantity = e.quantity
                same.save(update_fields=["quantity"])
        for e in unmatched:
            same = (_take(left, lambda t, e=e: t.gear_item_id == e.gear_item_id)
                    or TrekEntry(trek=trek, gear_item_id=e.gear_item_id))
            same.quantity, same.worn, same.consumable = e.quantity, e.worn, e.consumable
            same.save()
        for gone in left:
            gone.delete()


def follow_all(**of):
    """Every Trek of these Pack Lists that has not left yet follows its list."""
    for trek in Trek.objects.filter(status=Trek.Status.PLANNED, **of).distinct():
        if trek.follows_list:
            follow(trek)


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

    @classmethod
    def of(cls, trek):
        """A Trek on its own, with its Entries prefetched."""
        rows = trek.entries.all()
        return cls(trek=trek, base=summarize(rows).base, packed=sum(1 for e in rows if e.packed), total=len(rows))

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
