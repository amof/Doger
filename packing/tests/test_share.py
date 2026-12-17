"""Ticket 12: Share Link for a Pack List."""

import io
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from gear.models import Label

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def shared(signed_in, hiker, pack_list, make_item):
    tent = make_item("X-Mid 1", weight_grams=794, price=Decimal("260"), notes="Secret campsite near the lake")
    tent.labels.add(Label.objects.create(owner=hiker, name="solo"))
    pack_list.description = "No resupply"
    pack_list.save()
    pack_list.entries.create(gear_item=tent)
    pack_list.entries.create(gear_item=make_item("Food", "Food", weight_grams=750), quantity=3, consumable=True)
    signed_in.post(f"/lists/{pack_list.pk}/share/", {"share": "on"}, **HX)
    pack_list.refresh_from_db()
    return pack_list


def test_switching_sharing_on_makes_an_unguessable_link(shared):
    assert len(shared.share_token) >= 16
    assert shared.share_url == f"https://doger.example.org/s/{shared.share_token}/"


def test_anyone_can_open_it_without_signing_in(client, shared):
    response = client.get(f"/s/{shared.share_token}/")

    html = response.content.decode()
    assert response.status_code == 200
    assert "X-Mid 1" in html and "No resupply" in html and "794 g" in html
    assert "Consumable" in html and "2.25 kg" in html
    assert "Base Weight by Category" in html


def test_visitors_without_a_profile_can_choose_the_theme_there(client, shared):
    assert "data-theme-switch" in client.get(f"/s/{shared.share_token}/").content.decode()


def test_it_never_shows_prices_notes_labels_or_the_owner(client, shared):
    html = client.get(f"/s/{shared.share_token}/").content.decode()

    assert "260" not in html and "€" not in html
    assert "Secret campsite" not in html
    assert "#solo" not in html and ">solo<" not in html
    assert "hiker" not in html


def test_it_is_not_indexed(client, shared):
    response = client.get(f"/s/{shared.share_token}/")

    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert '<meta name="robots" content="noindex, nofollow">' in response.content.decode()


def test_visitors_can_switch_to_imperial(client, shared):
    html = client.get(f"/s/{shared.share_token}/?units=imperial").content.decode()

    assert "1.75 lb" in html and "794 g" not in html


def test_switching_it_off_kills_the_link_and_on_again_makes_a_new_one(signed_in, client, shared):
    old = shared.share_token

    signed_in.post(f"/lists/{shared.pk}/share/", {}, **HX)
    assert client.get(f"/s/{old}/").status_code == 404

    signed_in.post(f"/lists/{shared.pk}/share/", {"share": "on"}, **HX)
    shared.refresh_from_db()
    assert shared.share_token and shared.share_token != old
    assert client.get(f"/s/{old}/").status_code == 404
    assert client.get(f"/s/{shared.share_token}/").status_code == 200


def test_unknown_links_are_not_found(client, shared):
    assert client.get("/s/not-a-real-token/").status_code == 404


def test_only_the_owner_can_switch_sharing(client, other, pack_list):
    client.force_login(other)

    assert client.post(f"/lists/{pack_list.pk}/share/", {"share": "on"}, **HX).status_code == 404


def test_switching_sharing_answers_with_the_share_box_only(signed_in, pack_list):
    html = signed_in.post(f"/lists/{pack_list.pk}/share/", {"share": "on"}, **HX).content.decode()

    assert html.lstrip().startswith('<section class="card card-pad" id="share-box">') and "/s/" in html
    assert 'id="entry-rows"' not in html


def test_editor_shows_the_link_with_open_and_copy(signed_in, shared):
    html = signed_in.get(f"/lists/{shared.pk}/").content.decode()

    assert shared.share_url in html and f'data-copy="{shared.share_url}"' in html


def test_photos_are_served_for_gear_in_the_shared_list_only(client, settings, tmp_path, hiker, shared, make_item):
    settings.MEDIA_ROOT = tmp_path
    buf = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buf, "WEBP")
    tent = shared.entries.first().gear_item
    tent.image.save("image.webp", SimpleUploadedFile("t.webp", buf.getvalue()))
    elsewhere = make_item("Not in the list")
    elsewhere.image.save("image.webp", SimpleUploadedFile("t.webp", buf.getvalue()))

    assert client.get(f"/s/{shared.share_token}/image/{tent.pk}/").status_code == 200
    assert client.get(f"/s/{shared.share_token}/image/{elsewhere.pk}/").status_code == 404
    assert client.get(f"/s/{shared.share_token}/image/{tent.pk}/thumb/").status_code == 200
    assert client.get(f"/s/{shared.share_token}/image/{elsewhere.pk}/thumb/").status_code == 404
    assert f"/s/{shared.share_token}/image/{tent.pk}/thumb/" in client.get(f"/s/{shared.share_token}/").content.decode()


def test_shared_photos_are_kept_by_the_visitors_browser_only(client, settings, tmp_path, shared):
    settings.MEDIA_ROOT = tmp_path
    buf = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buf, "WEBP")
    tent = shared.entries.first().gear_item
    tent.image.save("image.webp", SimpleUploadedFile("t.webp", buf.getvalue()))

    for url in (f"/s/{shared.share_token}/image/{tent.pk}/", f"/s/{shared.share_token}/image/{tent.pk}/thumb/"):
        cache_control = client.get(url)["Cache-Control"]
        assert "private" in cache_control and "public" not in cache_control
