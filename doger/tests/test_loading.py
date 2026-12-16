"""Ticket 27: the loading line and reduced motion are on every signed-in page."""

from pathlib import Path

from django.conf import settings


def test_signed_in_pages_have_the_loading_line(client, django_user_model):
    client.force_login(django_user_model.objects.create(username="hiker"))

    assert 'data-loading-bar' in client.get("/").content.decode()


def test_the_stylesheet_turns_motion_off_when_asked():
    css = (Path(settings.BASE_DIR) / "static" / "doger" / "doger.css").read_text(encoding="utf-8")

    assert "@media (prefers-reduced-motion: reduce)" in css
