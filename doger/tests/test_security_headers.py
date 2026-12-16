"""Content-Security-Policy on every page, no inline scripts for it to block, and oversized uploads refused."""

import re
from pathlib import Path

import pytest
from django.conf import settings

TEMPLATES = sorted(
    p for p in Path(settings.BASE_DIR).glob("**/templates/**/*.html")
    if ".venv" not in p.parts and "staticfiles" not in p.parts
)


@pytest.fixture
def user(django_user_model, client):
    user = django_user_model.objects.create_user("ada")
    client.force_login(user)
    return user


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/", "/auth/login/", "/admin/"])
def test_pages_allow_scripts_only_from_doger_itself(client, user, url):
    policy = client.get(url, follow=True)["Content-Security-Policy"]

    assert "script-src 'self'" in policy
    assert "unsafe-inline" not in policy.split("script-src")[1].split(";")[0]
    assert "frame-ancestors 'none'" in policy


def test_the_templates_were_found():
    assert len(TEMPLATES) > 20


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: p.relative_to(settings.BASE_DIR).as_posix())
def test_templates_have_no_inline_script_the_policy_would_block(path):
    html = path.read_text(encoding="utf-8")

    assert not [tag for tag in re.findall(r"<script\b[^>]*>", html) if "src=" not in tag], "inline <script>"
    assert not re.findall(r"\son[a-z]+\s*=", html), "inline event handler"
    assert "javascript:" not in html


@pytest.mark.django_db
def test_an_upload_too_large_is_refused_before_it_is_read(client, user):
    response = client.post("/gear/new/", {"name": "Tent"}, CONTENT_LENGTH=str(settings.MAX_REQUEST_BYTES + 1))

    assert response.status_code == 413
    assert b"too large" in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("length", ["", "abc", "-1"])
def test_an_odd_content_length_is_left_to_django(client, user, length):
    response = client.get("/", CONTENT_LENGTH=length)

    assert response.status_code == 200
