"""Pack Lists and Treks in one place: what stands at the left, and the list or Trek chosen."""

import re

import pytest
from django.db.models import F

from packing.weights import summarize

pytestmark = pytest.mark.django_db


@pytest.fixture
def gear(make_item):
    return {name: make_item(name, weight_grams=w) for name, w in [("Old tent", 1500), ("New tent", 800), ("Tarp", 300)]}


def names(steps):
    return [s.trek.name for s in steps]


# ---------- what is chosen ----------

def test_it_opens_on_the_list_of_the_next_trek(signed_in, hiker, make_trek):
    used, next_one, unused = (hiker.pack_lists.create(name=n) for n in ("Alps", "Beaches", "Canyons"))
    make_trek("Last week", start=-7, source=used)
    make_trek("In May", start=40, source=next_one)

    context = signed_in.get("/lists/").context

    assert [line.pack_list.name for line in context["overview"].lists] == ["Beaches", "Alps", "Canyons"]
    assert context["line"].pack_list == next_one
    assert signed_in.get(f"/lists/?list={unused.pk}").context["line"].pack_list == unused


@pytest.mark.parametrize("value", ["abc", "", "²", "999999", "9" * 30])
def test_a_list_that_is_not_there_shows_the_first_one(signed_in, pack_list, value):
    assert signed_in.get(f"/lists/?list={value}").context["line"].pack_list == pack_list


def test_a_list_shows_its_own_treks_only(signed_in, hiker, pack_list, make_trek):
    make_trek("Mine", source=pack_list)
    make_trek("Other list", source=hiker.pack_lists.create(name="Winter"))

    assert names(signed_in.get(f"/lists/?list={pack_list.pk}").context["outings"].steps) == ["Mine"]
    assert len(signed_in.get("/treks/").context["outings"].steps) == 2


def test_a_new_user_is_told_what_to_do(signed_in):
    assert "Make one for each kind of outing" in signed_in.get("/lists/").content.decode()
    assert "Plan one from a Pack List" in signed_in.get("/treks/").content.decode()


def test_a_list_with_a_name_that_cannot_be_saved_asks_again(signed_in, hiker):
    html = signed_in.post("/lists/", {"name": ""}).content.decode()

    assert 'id="new-list" aria-labelledby="nl-title" data-open-now' in html and not hiker.pack_lists.exists()


# ---------- the left side ----------

def test_the_treks_at_the_left_are_those_that_wait_then_the_latest(signed_in, pack_list, make_trek):
    for n in range(6):
        make_trek(f"Past {n}", start=-100 - n, source=pack_list)
    make_trek("Forgotten", start=-300, source=pack_list, status="planned")
    make_trek("Summer", start=90, source=pack_list)
    make_trek("Spring", start=20, source=pack_list)

    assert names(signed_in.get("/lists/").context["overview"].outings.latest) == ["Spring", "Summer", "Forgotten", "Past 0"]


def test_every_trek_that_waits_is_there_however_many(signed_in, pack_list, make_trek):
    for n in range(6):
        make_trek(f"Ahead {n}", start=10 + n, source=pack_list)
    make_trek("Past", source=pack_list)

    assert len(signed_in.get("/lists/").context["overview"].outings.latest) == 7


def test_a_list_is_told_by_gear_the_others_do_not_take(signed_in, hiker, make_item):
    tent, shoes, boots = (make_item(n, weight_grams=w) for n, w in (("Tent", 900), ("Shoes", 600), ("Boots", 800)))
    for i in (tent, shoes, boots):
        i.image = f"gear/{i.name}.webp"
        i.save()
    for name, taken in (("Summer", (tent, shoes)), ("Winter", (tent, boots))):
        pack_list = hiker.pack_lists.create(name=name)
        for i in taken:
            pack_list.entries.create(gear_item=i)

    lines = {line.pack_list.name: line for line in signed_in.get("/lists/").context["overview"].lists}

    assert (lines["Summer"].face, lines["Winter"].face) == (shoes, boots)
    assert lines["Winter"].photos == [tent, boots]  # the heaviest first


def test_what_is_chosen_is_marked_at_the_left(signed_in, pack_list, make_trek):
    recent = make_trek("Recent", start=-5, source=pack_list)
    old = [make_trek(f"Old {n}", start=-100 - n, source=pack_list) for n in range(6)][-1]

    def marked(url):
        return re.findall(r'<a [^>]*id="(browse-[a-z0-9-]+)"[^>]*aria-current="page"', signed_in.get(url).content.decode())

    assert marked("/lists/") == [f"browse-list-{pack_list.pk}"]
    assert marked("/treks/") == marked("/treks/?year=2020") == ["browse-all"]
    assert marked(f"/treks/?trek={recent.pk}") == [f"browse-trek-{recent.pk}"]
    assert marked(f"/treks/?trek={old.pk}") == ["browse-all"]  # not among the few at the left


def test_the_weights_of_treks_count_as_everywhere_else(signed_in, hiker, pack_list, gear, make_trek):
    # SQL adds them up on this page, Python on the others.
    done = make_trek("Done", source=pack_list, gear=[gear["Old tent"], gear["Tarp"]])
    done.entries.create(gear_item=gear["New tent"], quantity=3, frozen_weight_grams=0)
    ahead = make_trek("Ahead", start=9, gear=[gear["New tent"]])
    ahead.entries.create(gear_item=gear["Tarp"], quantity=2, packed=True)
    for way in ("worn", "consumable"):
        ahead.entries.create(gear_item=gear["Old tent"], packed=True, **{way: True})
    make_trek("Empty", start=20)
    hiker.gear_items.update(weight_grams=F("weight_grams") + 1)  # Done Treks keep their weights

    steps = signed_in.get("/treks/").context["outings"].steps

    assert [(s.trek.name, s.base, s.packed, s.total) for s in steps] == [
        ("Empty", 0, 0, 0), ("Ahead", 801 + 2 * 301, 3, 4), ("Done", 1800, 0, 3)]
    for s in steps:
        assert s.base == summarize(s.trek.entries.select_related("gear_item__category")).base


# ---------- one Trek ----------

def test_a_trek_says_what_changed_since_the_one_before_with_its_list(signed_in, hiker, pack_list, gear, make_trek):
    make_trek("Elsewhere", start=-20, source=hiker.pack_lists.create(name="Winter"), gear=[gear["Tarp"]])
    first = make_trek("First", start=-60, source=pack_list, gear=[gear["Old tent"]])
    second = make_trek("Second", start=-10, source=pack_list, gear=[gear["New tent"]])

    response = signed_in.get(f"/treks/?trek={second.pk}")

    panel = response.context["panel"]
    assert panel.before.trek == first
    assert ([i.name for i in panel.changes.added], [i.name for i in panel.changes.removed]) == (["New tent"], ["Old tent"])
    html = response.content.decode()
    assert f'Since <a href="/treks/?trek={first.pk}">First</a>' in html and "800 g" in html
    assert signed_in.get(f"/treks/?trek={first.pk}").context["panel"].before is None


def test_treks_without_a_list_are_not_compared_with_each_other(signed_in, make_trek):
    make_trek("One", start=-60)
    two = make_trek("Two", start=-10)

    assert signed_in.get(f"/treks/?trek={two.pk}").context["panel"].before is None


@pytest.mark.parametrize("start, status, says, link", [
    (9, "planned", "Start packing", ""), (-9, "planned", "To mark Done", "?done"), (-9, "done", "See what you carried", "")])
def test_a_trek_says_what_it_waits_for(signed_in, pack_list, gear, make_trek, start, status, says, link):
    trek = make_trek(start=start, status=status, source=pack_list, gear=[gear["Tarp"]])

    html = signed_in.get(f"/treks/?trek={trek.pk}").content.decode()

    assert says in html and f'href="/treks/{trek.pk}/{link}"' in html


def test_mark_done_opens_its_window_at_once(signed_in, pack_list, make_trek):
    trek = make_trek(start=-9, status="planned", source=pack_list)

    assert 'aria-labelledby="dd-title" data-open-now' in signed_in.get(f"/treks/{trek.pk}/?done").content.decode()
    assert 'aria-labelledby="dd-title" data-open-now' not in signed_in.get(f"/treks/{trek.pk}/").content.decode()


def test_another_users_trek_is_not_found(client, other, make_trek):
    trek = make_trek("Secret")
    client.force_login(other)

    assert client.get(f"/treks/?trek={trek.pk}").status_code == 404
    assert "Secret" not in client.get("/treks/").content.decode()


# ---------- all Treks ----------

@pytest.fixture
def journal(pack_list, gear, make_trek):
    make_trek("Tour du Viso", start=-400, source=pack_list, gear=[gear["Old tent"], gear["Old tent"]], distance_km=41)
    make_trek("Écrins", start=-800, gear=[gear["New tent"]], notes="Storm on the pass")
    make_trek("Queyras", start=10, source=pack_list)


def test_all_treks_by_year(signed_in, journal, day):
    outings = signed_in.get("/treks/").context["outings"]

    assert names(outings.ahead) == ["Queyras"]
    assert [(y.year, names(y.steps), y.nights) for y in outings.years] == [
        (day(-400).year, ["Tour du Viso"], 2), (day(-800).year, ["Écrins"], 2)]
    assert (len(outings.done), outings.nights, outings.km) == (2, 4, 41)


def test_the_treks_of_a_gear_item_or_of_a_year(signed_in, journal, gear, day):
    response = signed_in.get(f"/treks/?gear={gear['New tent'].pk}")

    assert names(response.context["outings"].steps) == ["Écrins"] and "Treks with New tent" in response.content.decode()
    assert names(signed_in.get(f"/treks/?year={day(-400).year}").context["outings"].steps) == ["Tour du Viso"]


@pytest.mark.parametrize("value", ["abc", "²", "9" * 30])
def test_a_filter_that_means_nothing_is_ignored(signed_in, journal, value):
    assert len(signed_in.get(f"/treks/?gear={value}").context["outings"].steps) == 3


def test_an_older_address_of_the_treks_of_a_list_leads_to_the_list(signed_in, journal, pack_list):
    assert signed_in.get(f"/treks/?list={pack_list.pk}").url == f"/lists/?list={pack_list.pk}"


def test_the_search_knows_names_lists_notes_and_years(signed_in, pack_list, make_trek, day):
    for n in range(7):
        make_trek(f"Trek {n}", start=-400 - n, source=pack_list, notes="Storm" if n == 3 else "")

    html = signed_in.get("/treks/").content.decode()

    assert "data-filter" in html
    assert f'data-text="Trek 3 Summer 3-day solo Storm {day(-403).year}"' in html


def test_another_users_gear_item_does_not_filter(client, other, journal, gear):
    client.force_login(other)

    context = client.get(f"/treks/?gear={gear['Old tent'].pk}").context

    assert context["item"] is None and context["outings"].steps == []
