"""Where Treks show up: the story of a list, the page of a Gear Item, and the Trek at hand."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def gear(make_item):
    return {name: make_item(name, weight_grams=w) for name, w in [("Old tent", 1500), ("New tent", 800), ("Tarp", 300)]}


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


# ---------- from a Gear Item ----------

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
