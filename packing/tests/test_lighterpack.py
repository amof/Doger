"""Ticket 17: LighterPack import."""

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from doger.fetch import Fetched, FetchError
from gear.models import GearItem
from packing.views import lighterpack as imports
from packing import lighterpack as lp

CSV = """Item Name,Category,desc,qty,weight,unit,url,price,worn,consumable
X-Mid 1,Shelter,2023,1,28,ounce,https://durstongear.com/x-mid,260,,
Groundhog stakes,Shelter,,6,0.46,ounce,,,,
Cumulus Quilt 350,Sleep,,1,660,gram,,,,
"Toaks pot, 550 ml",Cook,titanium,1,2.6,ounce,,35.5,,
Houdini,Clothing,,1,102,gram,,,Worn,
Food (per day),Consumables,,4,0.75,kilogram,,,,Consumable
Water,Consumables,,1,2,pound,,,,Consumable
"""


def test_parses_lighterpack_csv_converting_units():
    rows = lp.parse(CSV.encode())

    assert [(r.name, r.category, r.qty, r.grams) for r in rows] == [
        ("X-Mid 1", "Shelter", 1, 794), ("Groundhog stakes", "Shelter", 6, 13), ("Cumulus Quilt 350", "Sleep", 1, 660),
        ("Toaks pot, 550 ml", "Cook", 1, 74), ("Houdini", "Clothing", 1, 102), ("Food (per day)", "Consumables", 4, 750),
        ("Water", "Consumables", 1, 907),
    ]
    assert rows[4].worn and not rows[4].consumable
    assert rows[5].consumable and rows[3].price == "35.5" and rows[0].original == "28 ounce"


@pytest.mark.parametrize("bad", [b"name,weight\nx,1\n", b"", b"Item Name,Category,desc,qty,weight,unit,url,price,worn,consumable\nx,y,,1,3,stone,,,,\n"])
def test_refuses_files_that_are_not_lighterpack_lists(bad):
    with pytest.raises(lp.ImportError_):
        lp.parse(bad)


HEADER = CSV.splitlines()[0].encode()


@pytest.mark.parametrize("body", [
    b"PK\x03\x04\x14\x00\x06\x00\r\x08abc\x00\rdef,\n1,2",  # a spreadsheet, not saved as CSV
    HEADER + b"\nTent,Shelter," + b"x" * 200_000 + b",1,800,gram,,,,\n",  # a cell larger than Python's csv reads
], ids=["xlsx", "huge cell"])
def test_a_file_csv_cannot_read_gets_a_message_not_an_error_page(signed_in, body):
    response = signed_in.post("/lists/import/", {"csv_file": SimpleUploadedFile("list.csv", body)})

    assert response.status_code == 200 and "This is not a LighterPack CSV export" in response.content.decode()


@pytest.mark.parametrize("end", ["\r", "\r\n"], ids=["old Mac", "Windows"])
def test_reads_a_list_whatever_its_line_ends(end):
    assert lp.parse(CSV.replace("\n", end).encode()) == lp.parse(CSV.encode())


@pytest.mark.parametrize("link, csv", [
    ("https://lighterpack.com/r/q3k9vd", "https://lighterpack.com/csv/q3k9vd"),
    ("lighterpack.com/r/abc", None), ("https://evil.example/r/abc", None), ("http://10.0.0.1/csv/abc", None),
])
def test_only_lighterpack_share_links_are_fetched(link, csv):
    if csv:
        assert lp.csv_url(link) == csv
    else:
        with pytest.raises(lp.ImportError_):
            lp.csv_url(link)


pytestmark = pytest.mark.django_db


@pytest.fixture
def mine(hiker, make_item):
    make_item("X-Mid 1", brand="Durston", weight_grams=794)
    make_item("Quilt 350", "Sleep System", brand="Cumulus", weight_grams=650)
    make_item("Groundhog stake", brand="MSR", weight_grams=13)
    make_item("Old pot", "Kitchen", status="retired")
    sleep = hiker.categories.get(name="Sleep System")
    return {"sleep": sleep}


@pytest.fixture
def fetched(monkeypatch):
    calls = []

    def fake_fetch(url, **kwargs):
        calls.append(url)
        if url == "https://lighterpack.com/csv/q3k9vd":
            return Fetched(url, "text/csv", CSV.encode(), filename="PCT Section J.csv")
        raise FetchError("The site answered 404.")

    monkeypatch.setattr(imports, "fetch", fake_fetch)
    return calls


def test_share_link_is_read_through_the_guarded_fetcher(signed_in, fetched, mine):
    response = signed_in.post("/lists/import/", {"link": "https://lighterpack.com/r/q3k9vd"})

    assert response.url == "/lists/import/review/"
    assert fetched == ["https://lighterpack.com/csv/q3k9vd"]
    assert signed_in.session["lighterpack_import"]["name"] == "PCT Section J"


def test_csv_upload_works_too(signed_in, mine):
    upload = SimpleUploadedFile("Summer trip.csv", CSV.encode(), content_type="text/csv")

    signed_in.post("/lists/import/", {"csv_file": upload})

    assert signed_in.session["lighterpack_import"]["name"] == "Summer trip"


def test_review_defaults(signed_in, hiker, fetched, mine):
    signed_in.post("/lists/import/", {"link": "https://lighterpack.com/r/q3k9vd"})

    page = signed_in.get("/lists/import/review/")
    review, html = page.context["review"], page.content.decode()

    cats = {c.name: (c.match.name if c.match else None) for c in review.categories}
    assert cats == {"Shelter": "Shelter", "Sleep": None, "Cook": None, "Clothing": "Clothing", "Consumables": None}
    rows = {r.row.name: r for r in review.rows}
    assert rows["X-Mid 1"].exact.name == "X-Mid 1"                       # same name
    assert rows["Cumulus Quilt 350"].exact.name == "Quilt 350"           # brand + name
    assert rows["Cumulus Quilt 350"].weight_differs                      # 660 g vs 650 g
    assert rows["Groundhog stakes"].exact is None
    assert rows["Groundhog stakes"].similar.name == "Groundhog stake"    # hint, not linked
    assert rows["Groundhog stakes"].default == lp.NEW
    assert [f'name="row_{n}"' in html for n in range(8)] == [True] * 7 + [False]
    assert [f'name="cat_{n}"' in html for n in range(6)] == [True] * 5 + [False]
    quilt, stake = rows["Cumulus Quilt 350"].exact, rows["Groundhog stakes"].similar
    assert f'<option value="link:{quilt.pk}" selected>' in html and f'<option value="link:{stake.pk}">' in html
    assert "yours is 650 g: yours is kept." in html and "Similar to your <b>Groundhog stake</b>" in html


def test_importing_creates_the_pack_list_categories_and_gear(signed_in, hiker, fetched, mine):
    signed_in.post("/lists/import/", {"link": "https://lighterpack.com/r/q3k9vd"})
    review = signed_in.get("/lists/import/review/").context["review"]
    rows = {r.row.name: place for place, r in enumerate(review.rows)}
    stake = hiker.gear_items.get(name="Groundhog stake")

    response = signed_in.post("/lists/import/review/", {
        "list_name": "PCT J", "cat_0": hiker.categories.get(name="Shelter").pk, "cat_1": mine["sleep"].pk,
        "cat_2": "", "cat_3": hiker.categories.get(name="Clothing").pk, "cat_4": "",
        f"row_{rows['Groundhog stakes']}": f"link:{stake.pk}", f"row_{rows['Water']}": "skip",
    })

    pl = hiker.pack_lists.get(name="PCT J")
    assert response.url == f"/lists/{pl.pk}/"
    entries = {(e.gear_item.name, e.quantity, e.worn, e.consumable) for e in pl.entries.select_related("gear_item")}
    assert entries == {("X-Mid 1", 1, False, False), ("Groundhog stake", 6, False, False), ("Quilt 350", 1, False, False),
                       ("Toaks pot, 550 ml", 1, False, False), ("Houdini", 1, True, False), ("Food (per day)", 4, False, True)}
    assert hiker.gear_items.get(name="Quilt 350").weight_grams == 650                      # yours is kept
    pot = hiker.gear_items.get(name="Toaks pot, 550 ml")
    assert (pot.category.name, pot.weight_grams, pot.price, pot.notes) == ("Cook", 74, Decimal("35.50"), "titanium")
    assert hiker.categories.filter(name="Consumables").exists() and not hiker.categories.filter(name="Sleep").exists()
    assert not GearItem.objects.filter(name="Water").exists()
    assert "lighterpack_import" not in signed_in.session


def test_a_category_with_the_same_name_is_reused_not_duplicated(signed_in, hiker, fetched, mine):
    signed_in.post("/lists/import/", {"link": "https://lighterpack.com/r/q3k9vd"})

    signed_in.post("/lists/import/review/", {"list_name": "x"})

    assert hiker.categories.filter(name__iexact="shelter").count() == 1
    assert hiker.categories.filter(name="Cook").count() == 1


def test_fetch_problems_are_shown(signed_in, fetched):
    response = signed_in.post("/lists/import/", {"link": "https://lighterpack.com/r/missing"})

    assert "404" in response.content.decode()


def test_an_empty_file_is_refused_with_a_reason(signed_in):
    page = signed_in.post("/lists/import/", {"csv_file": SimpleUploadedFile("empty.csv", b"")}).content.decode()

    assert "The submitted file is empty." in page


def test_review_without_an_import_goes_back_to_the_start(signed_in):
    assert signed_in.get("/lists/import/review/").url == "/lists/import/"


HEADER = "Item Name,Category,desc,qty,weight,unit,url,price,worn,consumable\n"


@pytest.mark.parametrize("weight", ["NaN", "Infinity", "-5", "1e999999", "abc"])
def test_weights_that_are_not_real_count_as_zero(weight):
    assert lp.parse(f"{HEADER}Stake,Shelter,,1,{weight},gram,,,,\n".encode())[0].grams == 0


@pytest.mark.parametrize("qty, kept", [("1e30", 1), ("NaN", 1), ("-4", 1), ("20000", 9999)])
def test_quantities_stay_between_one_and_the_most_an_entry_takes(qty, kept):
    assert lp.parse(f"{HEADER}Stake,Shelter,,{qty},13,gram,,,,\n".encode())[0].qty == kept


@pytest.mark.parametrize("price", ["1e20", "-5", "NaN", "abc"])
def test_prices_that_are_not_real_are_left_empty(price):
    assert lp.parse(f"{HEADER}Stake,Shelter,,1,13,gram,,{price},,\n".encode())[0].price == ""


def test_a_list_with_odd_numbers_and_choices_still_imports(signed_in, hiker):
    rows = "Stake,Shelter,,1e30,-5,gram,,1e20,,\nPot,Kitchen,,2,NaN,gram,,NaN,,\n"
    signed_in.post("/lists/import/", {"csv_file": SimpleUploadedFile("odd.csv", (HEADER + rows).encode())})

    response = signed_in.post("/lists/import/review/", {
        "list_name": "Odd", "cat_0": "abc", "cat_1": "²", "row_0": "link:²", "row_1": "link:abc",
    })

    assert response.status_code == 302
    stake, pot = GearItem.objects.filter(owner=hiker).order_by("-name")
    assert (stake.name, stake.weight_grams, stake.quantity_owned, stake.price) == ("Stake", 0, 1, None)
    assert (pot.name, pot.weight_grams, pot.quantity_owned) == ("Pot", 0, 2)


def test_a_long_description_goes_whole_to_the_notes():
    """It was cut to 150 characters, the most the former Model held."""
    text = "Warm. " * 60
    rows = lp.parse((HEADER + f'Quilt,Sleep,"{text}",1,500,gram,,,,\n').encode())

    assert rows[0].desc == text.strip()


# ---------- importing, without the pages ----------

def taken(imported):
    return {(e.gear_item.name, e.gear_item.category.name) for e in imported.pack_list.entries.all()}


@pytest.fixture
def reviewed(hiker, mine):
    return lp.review(hiker, lp.parse(CSV.encode()))


def test_what_is_left_open_goes_as_suggested(hiker, reviewed):
    done = lp.import_list(reviewed, "PCT")

    assert (done.linked, done.new, done.skipped) == (2, 5, 0)
    assert [c.name for c in done.categories] == ["Cook", "Consumables"]  # not "Sleep": its only row is linked
    assert {("X-Mid 1", "Shelter"), ("Quilt 350", "Sleep System"), ("Toaks pot, 550 ml", "Cook")} < taken(done)


def test_skipped_rows_leave_nothing_behind(hiker, reviewed):
    before = hiker.gear_items.count(), hiker.categories.count()

    done = lp.import_list(reviewed, "Empty", dict.fromkeys(range(7), lp.SKIP))

    assert (done.linked, done.new, done.skipped, done.categories) == (0, 0, 7, [])
    assert (hiker.gear_items.count(), hiker.categories.count()) == before


def test_new_gear_goes_in_the_category_chosen_for_its_own(hiker, reviewed):
    kitchen = hiker.categories.get(name="Kitchen")

    done = lp.import_list(reviewed, "PCT", categories={"Cook": kitchen.pk})

    assert ("Toaks pot, 550 ml", "Kitchen") in taken(done)
    assert [c.name for c in done.categories] == ["Consumables"]


@pytest.mark.parametrize("whose", ["theirs", "retired", "gone"])
def test_gear_that_cannot_be_taken_makes_a_new_one(hiker, other, reviewed, make_item, whose):
    if whose == "theirs":
        chosen = make_item("X-Mid 1", owner=other).pk
    else:
        chosen = hiker.gear_items.get(name="Old pot").pk if whose == "retired" else 999_999

    done = lp.import_list(reviewed, "PCT", {0: chosen})

    entry = done.pack_list.entries.get(gear_item__name="X-Mid 1")
    assert entry.gear_item.owner == hiker and entry.gear_item_id != chosen
    assert done.linked == 1  # the quilt


def test_a_category_of_someone_else_is_not_used(other, reviewed):
    done = lp.import_list(reviewed, "PCT", categories={"Cook": other.categories.first().pk})

    assert {e.gear_item.category.owner_id for e in done.pack_list.entries.all()} == {done.pack_list.owner_id}


def test_names_match_whatever_the_case_of_their_accents(hiker, make_item):
    stove = make_item("RÉCHAUD")

    [suggestion] = lp.review(hiker, lp.parse((HEADER + "réchaud,Cook,,1,80,gram,,,,\n").encode())).rows

    assert suggestion.exact == stove
