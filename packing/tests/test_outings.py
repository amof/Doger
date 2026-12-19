"""Where Treks show up: the page of lists and Treks, the story of a list, the journal, and the Trek at hand."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def gear(make_item):
    return {name: make_item(name, weight_grams=w) for name, w in [("Old tent", 1500), ("New tent", 800), ("Tarp", 300)]}


# ---------- Pack Lists and Treks ----------

def test_the_page_shows_lists_and_treks_the_latest_first(signed_in, pack_list, gear, make_trek):
    pack_list.entries.create(gear_item=gear["New tent"])
    make_trek("Past", start=-30, source=pack_list, gear=[gear["Old tent"]])
    make_trek("Back", start=-5, source=pack_list, status="planned")
    make_trek("Next", start=20, source=pack_list, gear=[gear["New tent"]])

    response = signed_in.get("/lists/")

    assert [s.trek.name for s, _list in response.context["treks"]] == ["Next", "Back", "Past"]
    html = response.content.decode()
    assert "Summer 3-day solo" in html and "800 g" in html and "1.50 kg" in html
    assert html.count("To mark Done") == 1 and "0 of 1 packed" in html


def test_treks_not_done_are_always_shown_and_the_past_ones_fill_up(signed_in, pack_list, make_trek):
    for n in range(8):
        make_trek(f"Past {n}", start=-100 - n, source=pack_list)
    make_trek("Forgotten", start=-300, source=pack_list, status="planned")

    shown = [s.trek.name for s, _list in signed_in.get("/lists/").context["treks"]]

    assert shown == ["Past 0", "Past 1", "Past 2", "Forgotten"]


def test_a_new_user_is_told_what_to_do(signed_in):
    html = signed_in.get("/lists/").content.decode()

    assert "Make one for each kind of outing" in html and "Plan one from a Pack List" in html


# ---------- the story of a list ----------

def test_a_list_tells_how_it_evolved(signed_in, pack_list, gear, make_trek):
    make_trek("First", start=-90, source=pack_list, gear=[gear["Old tent"]])
    make_trek("Second", start=-60, source=pack_list, gear=[gear["Old tent"]])
    make_trek("Third", start=-30, source=pack_list, gear=[gear["New tent"]])
    pack_list.entries.create(gear_item=gear["New tent"])
    pack_list.entries.create(gear_item=gear["Tarp"])
    make_trek("Next", start=10, source=pack_list)

    response = signed_in.get(f"/lists/{pack_list.pk}/treks/")
    story = response.context["story"]

    assert [s.trek.name for s in story.planned] == ["Next"]
    assert (story.now.base, story.now.heavier, [i.name for i in story.now.changes.added]) == (1100, 300, ["Tarp"])
    assert [[s.trek.name for s in v.steps] for v in story.versions] == [["Third"], ["Second", "First"]]
    third = story.versions[0].opening
    assert (third.lighter, [i.name for i in third.changes.added], [i.name for i in third.changes.removed]) == (
        700, ["New tent"], ["Old tent"])
    html = response.content.decode()
    assert "and 1 Trek before it, same gear" in html and "First Trek" in html and "− Old tent" in html


def test_many_treks_stay_readable(signed_in, pack_list, gear, make_trek):
    for n in range(20):  # the gear changes every fourth Trek
        make_trek(f"Trek {n}", start=-300 + n, source=pack_list, gear=[gear["Old tent" if n // 4 % 2 else "New tent"]])

    response = signed_in.get(f"/lists/{pack_list.pk}/treks/")

    story = response.context["story"]
    assert (len(story.recent), len(story.older), story.older_treks) == (3, 2, 8)
    assert "8 older Treks" in response.content.decode()


def test_a_trek_to_mark_done_stands_alone(signed_in, pack_list, gear, make_trek):
    make_trek("Done", start=-20, source=pack_list, gear=[gear["Tarp"]])
    make_trek("Back", start=-5, source=pack_list, status="planned", gear=[gear["Tarp"]])

    story = signed_in.get(f"/lists/{pack_list.pk}/treks/").context["story"]

    assert [[s.trek.name for s in v.steps] for v in story.versions] == [["Back"], ["Done"]]


def test_the_treks_button_of_a_list(signed_in, pack_list, make_trek):
    def button():
        return signed_in.get(f"/lists/{pack_list.pk}/").context["treks_button"]

    assert not button()["shown"]
    make_trek(source=pack_list)
    assert (button()["count"], button()["to_close"]) == (1, False)
    make_trek(source=pack_list, start=-3, status="planned")
    assert (button()["count"], button()["to_close"]) == (2, True)


# ---------- the journal ----------

@pytest.fixture
def journal(signed_in, pack_list, gear, make_trek):
    make_trek("Tour du Viso", start=-400, source=pack_list, gear=[gear["Old tent"]], distance_km=41)
    make_trek("Écrins", start=-800, gear=[gear["New tent"]], notes="Storm on the pass")
    make_trek("Queyras", start=10, source=pack_list)

    def names(query=""):
        context = signed_in.get(f"/treks/{query}").context
        return [s.trek.name for s in context["ahead"]] + [s.trek.name for y in context["years"] for s in y.steps]
    return names


def test_the_journal_has_every_trek_by_year(signed_in, journal, day):
    assert journal() == ["Queyras", "Tour du Viso", "Écrins"]
    years = signed_in.get("/treks/").context["years"]
    assert [(y.year, y.nights) for y in years] == [(day(-400).year, 2), (day(-800).year, 2)]
    assert years[0].km == 41


@pytest.mark.parametrize("query, names", [
    ("?q=viso", ["Tour du Viso"]), ("?q=écrins", ["Écrins"]), ("?q=STORM", ["Écrins"]),
    ("?q=summer", ["Queyras", "Tour du Viso"]), ("?q=nowhere", []),
])
def test_searching_the_journal(journal, query, names):
    assert journal(query) == names


def test_the_journal_of_a_list_a_gear_item_or_a_year(signed_in, journal, pack_list, gear, day):
    assert journal(f"?list={pack_list.pk}") == ["Queyras", "Tour du Viso"]
    assert journal(f"?gear={gear['New tent'].pk}") == ["Écrins"]
    assert journal(f"?year={day(-400).year}") == ["Tour du Viso"]
    assert "1 Trek with New tent" in signed_in.get(f"/treks/?gear={gear['New tent'].pk}").content.decode()


@pytest.mark.parametrize("value", ["abc", "²", "9" * 30])
def test_a_filter_that_means_nothing_is_ignored(journal, value):
    assert len(journal(f"?list={value}&gear={value}")) == 3


def test_the_journal_is_the_users_own(client, other, journal, gear):
    client.force_login(other)

    context = client.get(f"/treks/?gear={gear['Old tent'].pk}").context
    assert context["count"] == 0 and context["item"] is None


def test_a_gear_item_says_where_it_goes(signed_in, pack_list, gear, make_trek):
    pack_list.entries.create(gear_item=gear["Tarp"])
    for n in range(9):
        make_trek(f"Trek {n}", start=-10 * (n + 1), gear=[gear["Tarp"]])
    url = f"/treks/?gear={gear['Tarp'].pk}"

    page = signed_in.get(f"/gear/{gear['Tarp'].pk}/").content.decode()
    assert f'<a class="item-name" href="/lists/{pack_list.pk}/">Summer 3-day solo</a>' in page
    assert "Trek 7" in page and "Trek 8" not in page and "All 9 Treks" in page and url in page
    assert url in signed_in.get("/gear/").content.decode()  # from its Usage in the inventory
    assert "In no Pack List" in signed_in.get(f"/gear/{gear['Old tent'].pk}/sheet/").content.decode()


# ---------- the Trek at hand ----------

@pytest.mark.parametrize("start, text", [(31, None), (30, "in 30 days"), (1, "tomorrow"), (0, "now"), (-1, "now"), (-5, None)])
def test_the_next_trek_is_at_hand_on_every_page(signed_in, make_trek, start, text):
    trek = make_trek("Queyras", start=start, status="planned")

    page = signed_in.get("/").content.decode()

    assert ("trek-at-hand" in page) is (text is not None)
    if text:
        assert f"<span>{text}</span>" in page
        assert "trek-at-hand" not in signed_in.get(f"/treks/{trek.pk}/").content.decode()


def test_a_done_trek_is_not_at_hand(signed_in, make_trek):
    make_trek(start=0, status="done")

    assert "trek-at-hand" not in signed_in.get("/").content.decode()
