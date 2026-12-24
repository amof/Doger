"""Ticket 09: reading product pages and the "Fetch details" flow."""

import io
import json
import os
import time
from decimal import Decimal

import pytest
from django.core.files.storage import default_storage
from PIL import Image

from gear.views import autofill as autofill_views
from gear.autofill import decode, extract
from doger.fetch import TOTAL_TIMEOUT, Fetched, FetchError
from gear.images import tmp_image_name
from gear.tests.test_images import DAMAGED_PNG

PRODUCT = {
    "@context": "https://schema.org", "@type": "Product", "name": "Microlight Alpine Jacket",
    "brand": {"@type": "Brand", "name": "Rab"}, "image": ["/img/microlight.jpg"],
    "weight": {"@type": "QuantitativeValue", "value": "390", "unitCode": "GRM"},
    "offers": {"@type": "Offer", "price": "260.00", "priceCurrency": "EUR"},
}


def page(ld=None, head=""):
    script = f'<script type="application/ld+json">{json.dumps(ld)}</script>' if ld else ""
    return f"<html><head><title>Shop · page</title>{head}{script}</head><body></body></html>"


def test_reads_json_ld_product():
    found = extract(page(PRODUCT), "https://www.rab.equipment/eu/microlight")

    assert found == {
        "name": "Microlight Alpine Jacket", "brand": "Rab", "weight_grams": 390, "price": Decimal("260.00"),
        "currency": "EUR", "image_url": "https://www.rab.equipment/img/microlight.jpg", "source": "rab.equipment",
    }


@pytest.mark.parametrize("weight, grams", [
    ({"value": 0.79, "unitCode": "KGM"}, 790), ({"value": "28", "unitText": "oz"}, 794),
    ("390 g", 390), ("Weight: 1,2 kg", 1200), ({"value": 12, "unitCode": "XYZ"}, None),
    # Thousands, as each language writes them. With three decimals, a kilogram is one all the same.
    ("1,200 g", 1200), ("1.200 g", 1200), ("Poids : 1 200 g", 1200), ("1\u202f200,5 g", 1200), ("1,250 kg", 1250),
    ("0.850 kg", 850), ("850.000 g", 850), ({"value": "1,200", "unitCode": "GRM"}, 1200),
    ({"value": "850.000", "unitCode": "GRM"}, 850), ({"value": "1,250", "unitCode": "KGM"}, 1250),
    # Two units for one weight, but not the same weight said twice.
    ("2 lb 3 oz", 992), ("2 lbs. 3.5 oz. (1006 g)", 1006), ("1 kg 200 g", 1200), ("2 lb / 907 g", 907), ("2 lb 32 oz", 907),
])
def test_weight_units(weight, grams):
    assert extract(page({**PRODUCT, "weight": weight}), "https://x.org/")["weight_grams"] == grams


@pytest.mark.parametrize("price, amount", [
    ("1,299", "1299"), ("1,299.00", "1299.00"), ("1.299,00", "1299.00"), ("1 299,50", "1299.50"), ("1'299.00", "1299.00"),
    ("1,234,567.89", "1234567.89"), ("12,5", "12.5"), ("259.95", "259.95"), (1299.5, "1299.5"), ("0,125", "0.125"),
    ("1,2,3", None), ("1,299.00.00", None),
])
def test_prices_are_read_however_they_are_written(price, amount):
    found = extract(page({**PRODUCT, "offers": {"price": price, "priceCurrency": "EUR"}}), "https://x.org/")

    assert found["price"] == (amount and Decimal(amount))


@pytest.mark.parametrize("image", [
    {"@type": "ImageObject", "name": "Front view", "url": "/img/tent.jpg"},
    [{"@type": "ImageObject", "name": "Front view", "contentUrl": "/img/tent.jpg", "url": "/photos/1"}, "/img/back.jpg"],
    {"@type": "ImageObject", "url": ["/img/tent.jpg"]},
])
def test_an_image_with_a_name_is_found_by_its_address(image):
    # Its name was taken for its address.
    assert extract(page({**PRODUCT, "image": image}), "https://x.org/p")["image_url"] == "https://x.org/img/tent.jpg"


def test_finds_the_product_inside_a_graph_and_offer_lists():
    ld = {"@graph": [{"@type": "WebPage"}, {**PRODUCT, "@type": ["Product"],
          "offers": [{"@type": "AggregateOffer", "lowPrice": 249, "priceCurrency": "EUR"}]}]}

    found = extract(page(ld), "https://x.org/")

    assert found["name"] == "Microlight Alpine Jacket" and found["price"] == Decimal("249")


def test_falls_back_to_opengraph_and_the_title():
    head = ('<meta property="og:title" content="X-Mid 1 Tent"><meta property="og:image" content="https://cdn.x.org/xmid.jpg">'
            '<meta property="product:price:amount" content="260"><meta property="product:price:currency" content="USD">'
            '<meta property="product:brand" content="Durston">')

    found = extract(page(head=head), "https://durstongear.com/x-mid")

    assert (found["name"], found["brand"], found["price"], found["currency"]) == ("X-Mid 1 Tent", "Durston", Decimal("260"), "USD")
    assert found["image_url"] == "https://cdn.x.org/xmid.jpg"
    assert extract(page(), "https://x.org/")["name"] == "Shop · page"


def test_broken_json_ld_is_ignored():
    html = '<html><head><title>T</title><script type="application/ld+json">{not json</script></head></html>'

    assert extract(html, "https://x.org/")["name"] == "T"


# --- the "Fetch details" endpoint --------------------------------------------------------------

def jpeg_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), (200, 60, 30)).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def web(monkeypatch):
    """Fake internet: URL → Fetched or FetchError."""
    pages = {}

    def fake_fetch(url, **kwargs):
        result = pages.get(url)
        if isinstance(result, Exception) or result is None:
            raise result or FetchError("The site answered 404.")
        return result

    monkeypatch.setattr(autofill_views, "fetch", fake_fetch)
    return pages


@pytest.fixture
def rab(web):
    web["https://www.rab.equipment/eu/microlight"] = Fetched(
        "https://www.rab.equipment/eu/microlight", "text/html", page(PRODUCT).encode())
    web["https://www.rab.equipment/img/microlight.jpg"] = Fetched(
        "https://www.rab.equipment/img/microlight.jpg", "image/jpeg", jpeg_bytes())
    return web


pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("media")]


def test_fetch_details_returns_the_fields_and_an_image(signed_in, rab):
    response = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"})

    data = response.json()
    assert data["fields"] == {"name": "Microlight Alpine Jacket", "brand": "Rab", "weight": "390", "price": "260.00",
                              "product_url": "https://www.rab.equipment/eu/microlight"}
    assert data["source"] == "rab.equipment"
    assert len(data["image_token"]) == 32
    preview = signed_in.get(f"/gear/autofill/image/{data['image_token']}/")
    assert preview.status_code == 200 and preview["Content-Type"] == "image/webp"


def test_weights_come_back_in_the_users_units(signed_in, hiker, rab):
    hiker.units = "imperial"
    hiker.save()

    data = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"}).json()

    assert data["fields"]["weight"] == "13.8"


def test_a_price_in_another_currency_is_left_out(signed_in, hiker, rab):
    hiker.currency = "USD"
    hiker.save()

    data = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"}).json()

    assert "price" not in data["fields"]
    assert "EUR" in data["notes"][0]


def test_the_page_and_its_image_share_one_time_limit(signed_in, rab, monkeypatch):
    # Each fetch had its own 20 s: a slow page, then a slow image, held a server thread for 40 s.
    deadlines = []
    fake_fetch = autofill_views.fetch

    def recording_fetch(url, **kwargs):
        deadlines.append(kwargs.get("deadline"))
        return fake_fetch(url, **kwargs)

    monkeypatch.setattr(autofill_views, "fetch", recording_fetch)
    started = time.monotonic()

    data = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"}).json()

    assert data["image_token"]
    assert len(deadlines) == 2 and deadlines[0] == deadlines[1]
    assert started + TOTAL_TIMEOUT <= deadlines[0] <= time.monotonic() + TOTAL_TIMEOUT


def test_fetch_errors_are_reported(signed_in, web):
    web["https://intranet.lan/"] = FetchError("intranet.lan is not a public internet address.")

    response = signed_in.post("/gear/autofill/", {"url": "https://intranet.lan/"})

    assert response.status_code == 422
    assert "not a public" in response.json()["error"]


def test_a_non_html_address_is_refused(signed_in, web):
    web["https://x.org/file.pdf"] = Fetched("https://x.org/file.pdf", "application/pdf", b"%PDF")

    assert signed_in.post("/gear/autofill/", {"url": "https://x.org/file.pdf"}).status_code == 422


def test_saving_attaches_the_fetched_image_and_cleans_up(signed_in, hiker, rab, media):
    data = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"}).json()

    signed_in.post("/gear/new/", {**data["fields"], "category": hiker.categories.get(name="Clothing").pk,
                                  "quantity_owned": 1, "fetched_image": data["image_token"]})

    item = hiker.gear_items.get()
    assert item.weight_grams == 390 and item.price == Decimal("260.00") and item.brand == "Rab"
    with Image.open(item.image.path) as img:
        assert img.format == "WEBP"
    assert not default_storage.exists(tmp_image_name(hiker, data["image_token"]))


def test_a_refused_form_still_shows_the_fetched_image(signed_in, hiker, rab):
    data = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"}).json()

    page = signed_in.post("/gear/new/", {**data["fields"], "category": hiker.categories.first().pk, "quantity_owned": 0,
                                         "fetched_image": data["image_token"]}).content.decode()

    assert f'src="/gear/autofill/image/{data["image_token"]}/"' in page


def test_another_users_fetched_image_cannot_be_used_or_seen(signed_in, client, hiker, other, rab):
    data = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"}).json()
    client.force_login(other)

    assert client.get(f"/gear/autofill/image/{data['image_token']}/").status_code == 404
    response = client.post("/gear/new/", {"name": "Mine", "category": other.categories.first().pk, "weight": 1,
                                          "quantity_owned": 1, "fetched_image": data["image_token"]})
    assert "fetched_image" in response.context["form"].errors


def test_a_damaged_product_image_is_skipped(signed_in, web):
    web["https://x.org/p"] = Fetched("https://x.org/p", "text/html", page({**PRODUCT, "image": "https://x.org/i"}).encode())
    web["https://x.org/i"] = Fetched("https://x.org/i", "image/png", DAMAGED_PNG)

    response = signed_in.post("/gear/autofill/", {"url": "https://x.org/p"})

    assert response.status_code == 200
    assert response.json()["image_token"] == ""
    assert "The product image could not be downloaded." in response.json()["notes"]


def test_an_image_that_is_not_an_image_is_skipped(signed_in, web):
    web["https://x.org/p"] = Fetched("https://x.org/p", "text/html", page({**PRODUCT, "image": "https://x.org/i"}).encode())
    web["https://x.org/i"] = Fetched("https://x.org/i", "image/jpeg", b"not really")

    data = signed_in.post("/gear/autofill/", {"url": "https://x.org/p"}).json()

    assert data["image_token"] == ""
    assert any("image" in n for n in data["notes"])


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-5", "1e999999", "abc"])
def test_weights_and_prices_that_are_not_real_are_ignored(value):
    ld = {**PRODUCT, "weight": {"value": value, "unitCode": "GRM"}, "offers": {"price": value, "priceCurrency": "EUR"}}
    head = f'<meta property="product:price:amount" content="{value}">'

    found = extract(page(ld, head=head), "https://x.org/")

    assert found["name"] == "Microlight Alpine Jacket"
    assert found["weight_grams"] is None and found["price"] is None


@pytest.mark.parametrize("depth", [900, 100_000])
def test_json_ld_nested_too_deep_is_ignored(depth):
    html = (f'<html><head><title>T</title><script type="application/ld+json">{"[" * depth}{"]" * depth}</script>'
            f'<script type="application/ld+json">{json.dumps(PRODUCT)}</script></head></html>')

    assert extract(html, "https://x.org/")["name"] == "Microlight Alpine Jacket"


def nested(value, depth, kind):
    for _ in range(depth):
        value = [value] if kind == "list" else {"name": value}
    return value


@pytest.mark.parametrize("kind", ["list", "object"])
@pytest.mark.parametrize("field", ["name", "brand", "image", "offers"])
def test_a_product_field_nested_too_deep_is_left_empty(field, kind):
    # Parsed fine, then read with no depth limit: a hostile page made Fetch details answer 500.
    ld = {**PRODUCT, field: nested("x", 2000, kind)}

    found = extract(page(ld), "https://x.org/")

    assert found["weight_grams"] == 390
    assert found["name"] == ("Microlight Alpine Jacket" if field != "name" else "Shop · page")


def test_a_graph_nested_too_deep_is_ignored():
    ld = {"@graph": nested({"@graph": []}, 2000, "list")}
    html = (f'<html><head><title>T</title><script type="application/ld+json">{json.dumps(ld)}</script>'
            f'<script type="application/ld+json">{json.dumps(PRODUCT)}</script></head></html>')

    assert extract(html, "https://x.org/")["name"] == "Microlight Alpine Jacket"


def test_fetch_details_on_a_hostile_page_answers(signed_in, web):
    web["https://x.org/p"] = Fetched("https://x.org/p", "text/html", page({**PRODUCT, "name": nested("x", 2000, "list")}).encode())

    response = signed_in.post("/gear/autofill/", {"url": "https://x.org/p"})

    assert response.status_code == 200


def test_an_uploaded_photo_wins_and_the_fetched_one_is_still_cleaned_up(signed_in, hiker, rab, media):
    from django.core.files.uploadedfile import SimpleUploadedFile

    data = signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"}).json()
    buf = io.BytesIO()
    Image.new("RGB", (30, 20), "red").save(buf, "PNG")

    signed_in.post("/gear/new/", {**data["fields"], "category": hiker.categories.get(name="Clothing").pk,
                                  "quantity_owned": 1, "fetched_image": data["image_token"],
                                  "new_image": SimpleUploadedFile("mine.png", buf.getvalue(), "image/png")})

    with Image.open(hiker.gear_items.get().image.path) as img:
        assert img.size == (30, 20)
    assert not default_storage.exists(tmp_image_name(hiker, data["image_token"]))


def fetched_image(media, user, token, hours_old):
    path = media / "tmp" / str(user.pk) / f"{token}.webp"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"webp")
    then = time.time() - hours_old * 3600
    os.utime(path, (then, then))
    return path


def test_fetch_details_forgets_every_users_old_fetched_images(signed_in, other, rab, media):
    # Only the User fetching had theirs cleaned up: abandoned images of others stayed for good.
    old = fetched_image(media, other, "a" * 32, hours_old=48)
    fresh = fetched_image(media, other, "b" * 32, hours_old=1)

    signed_in.post("/gear/autofill/", {"url": "https://www.rab.equipment/eu/microlight"})

    assert not old.exists() and fresh.exists()


def test_deleting_a_user_deletes_their_fetched_images(hiker, other, media, django_capture_on_commit_callbacks):
    theirs = fetched_image(media, other, "a" * 32, hours_old=1)
    mine = fetched_image(media, hiker, "b" * 32, hours_old=1)

    with django_capture_on_commit_callbacks(execute=True):
        other.delete()

    assert not theirs.parent.exists()
    assert mine.exists()


@pytest.mark.parametrize("body, charset, text", [
    ("<title>Veste légère été</title>".encode("latin-1"), "iso-8859-1", "Veste légère été"),
    ('<meta charset="windows-1252"><title>Réchaud 120 €</title>'.encode("cp1252"), "", "Réchaud 120 €"),
    ('<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-15"><title>Réchaud 120 €</title>'
     .encode("iso-8859-15"), "", "Réchaud 120 €"),
    ("<title>Prix 120 €</title>".encode("cp1252"), "iso-8859-1", "Prix 120 €"),  # browsers read latin-1 as Windows-1252
    ("<title>Été</title>".encode(), "", "Été"),
    (b"\xef\xbb\xbf" + "<title>Été</title>".encode(), "iso-8859-1", "Été"),  # a BOM wins
    ('<meta charset="utf-16"><title>Été</title>'.encode(), "", "Été"),  # as browsers: utf-16 in a meta is UTF-8
    ("<title>Été</title>".encode(), "no-such-charset", "Été"),
    ("<title>Été</title>".encode(), "hex", "Été"),  # Python knows these, but not to read text with
    ("<title>Été</title>".encode(), "idna", "Été"),
    ('<meta charset="undefined"><title>Été</title>'.encode(), "", "Été"),
])
def test_pages_are_read_in_the_encoding_they_declare(body, charset, text):
    # Every page was read as UTF-8: names from Latin-1 shops came out as "l\ufffdg\ufffdre".
    page = decode(body, charset)

    assert f"<title>{text}</title>" in page and "\ufffd" not in page


def test_fetch_details_reads_a_latin_1_page(signed_in, web):
    web["https://x.org/p"] = Fetched("https://x.org/p", "text/html", "<title>Veste légère</title>".encode("latin-1"),
                                     charset="iso-8859-1")

    data = signed_in.post("/gear/autofill/", {"url": "https://x.org/p"}).json()

    assert data["fields"]["name"] == "Veste légère"
