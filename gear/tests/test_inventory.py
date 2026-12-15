import pytest
from django.contrib.staticfiles import finders


@pytest.mark.django_db
def test_empty_gear_page_renders_in_the_doger_look(client, django_user_model):
    client.force_login(django_user_model.objects.create(username="hiker"))

    response = client.get("/")

    assert response.status_code == 200
    html = response.content.decode()
    assert "<h1>Gear</h1>" in html
    assert "No Gear Items yet" in html
    assert "doger/doger.css" in html
    assert "data-theme-toggle" in html
    assert 'aria-current="page"' in html


def test_stylesheet_and_script_are_shipped_as_static_files():
    assert finders.find("doger/doger.css")
    assert finders.find("doger/doger.js")
