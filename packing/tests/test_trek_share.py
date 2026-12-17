"""Ticket 16: Share Link for a Trek."""

import datetime
from decimal import Decimal

import pytest

from packing.models import Trek

pytestmark = pytest.mark.django_db


@pytest.fixture
def trek(signed_in, hiker, make_item):
    t = Trek.objects.create(owner=hiker, name="Eychauda", start_date=datetime.date(2026, 7, 12),
                            end_date=datetime.date(2026, 7, 14), distance_km=Decimal("48.3"), notes="Secret bivouac spot")
    t.entries.create(gear_item=make_item("X-Mid 1", weight_grams=794, price=Decimal("260")), packed=True)
    signed_in.post(f"/treks/{t.pk}/share/", {"share": "on"})
    t.refresh_from_db()
    return t


def test_sharing_a_trek_gives_a_public_link(client, trek):
    assert trek.share_url == f"https://doger.example.org/s/t/{trek.share_token}/"

    response = client.get(f"/s/t/{trek.share_token}/")

    html = response.content.decode()
    assert response.status_code == 200 and response["X-Robots-Tag"] == "noindex, nofollow"
    assert "Eychauda" in html and "12 Jul 2026" in html and "794 g" in html


def test_it_hides_prices_notes_checklist_and_distance(client, trek):
    html = client.get(f"/s/t/{trek.share_token}/").content.decode()

    assert "260" not in html and "Secret bivouac" not in html
    assert "packed" not in html.lower().replace("pack weight", "")
    assert "48.3" not in html


def test_a_done_trek_shows_frozen_weights(signed_in, client, hiker, trek):
    signed_in.post(f"/treks/{trek.pk}/done/", {"end_date": "2026-07-14"})
    tent = hiker.gear_items.get(name="X-Mid 1")
    tent.weight_grams = 700
    tent.save()

    html = client.get(f"/s/t/{trek.share_token}/").content.decode()

    assert "794 g" in html and "what was actually carried" in html


def test_switching_off_kills_the_link(signed_in, client, trek):
    old = trek.share_token

    signed_in.post(f"/treks/{trek.pk}/share/", {})

    assert client.get(f"/s/t/{old}/").status_code == 404


def test_trek_and_pack_list_links_do_not_mix(client, trek):
    assert client.get(f"/s/{trek.share_token}/").status_code == 404


def test_only_the_owner_can_share(client, other, trek):
    client.force_login(other)

    assert client.post(f"/treks/{trek.pk}/share/", {"share": "on"}).status_code == 404


def test_photo_thumbnails_are_served_for_gear_in_the_shared_trek_only(client, trek, make_item, settings, tmp_path):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    settings.MEDIA_ROOT = tmp_path
    buf = io.BytesIO()
    Image.new("RGB", (300, 200)).save(buf, "WEBP")
    tent = trek.entries.get().gear_item
    tent.image.save("image.webp", SimpleUploadedFile("t.webp", buf.getvalue()))
    elsewhere = make_item("Not on the Trek")
    elsewhere.image.save("image.webp", SimpleUploadedFile("t.webp", buf.getvalue()))

    assert client.get(f"/s/t/{trek.share_token}/image/{tent.pk}/thumb/").status_code == 200
    assert client.get(f"/s/t/{trek.share_token}/image/{elsewhere.pk}/thumb/").status_code == 404
    assert client.get(f"/s/t/not-a-real-token/image/{tent.pk}/thumb/").status_code == 404
    assert f"/s/t/{trek.share_token}/image/{tent.pk}/thumb/" in client.get(f"/s/t/{trek.share_token}/").content.decode()
