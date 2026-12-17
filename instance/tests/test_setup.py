"""The first-run setup page."""

import logging

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import RequestFactory
from django.utils import timezone

from instance.forms import SetupForm
from instance.middleware import InstanceMiddleware
from instance.models import InstanceSettings

PASSWORD = "correct horse battery staple"


@pytest.fixture
def fresh(instance_is_set_up):
    """A brand-new installation."""
    instance_is_set_up.setup_completed_at = None
    instance_is_set_up.save()
    return instance_is_set_up


def form_data(code, **overrides):
    data = {"setup_code": code, "username": "admin", "password1": PASSWORD, "password2": PASSWORD,
            "time_zone": "Europe/Brussels"}
    return {**data, **overrides}


@pytest.mark.parametrize("path", ["/", "/auth/login/", "/admin/", "/gear/new/"])
def test_every_page_leads_to_setup_until_it_is_done(client, fresh, path):
    response = client.get(path)

    assert response.status_code == 302
    assert response.url == "/setup/"


def test_healthz_works_before_setup(client, fresh):
    assert client.get("/healthz").status_code == 200


def test_opening_setup_prints_a_setup_code_in_the_logs(client, fresh, caplog):
    with caplog.at_level(logging.WARNING, logger="doger.setup"):
        response = client.get("/setup/")

    assert response.status_code == 200
    assert "setup code" in caplog.text
    fresh.refresh_from_db()
    assert fresh.setup_code_hash
    # Reloading the page does not replace the code.
    first_hash = fresh.setup_code_hash
    client.get("/setup/")
    fresh.refresh_from_db()
    assert fresh.setup_code_hash == first_hash


def test_setup_creates_the_local_admin_sets_the_time_zone_and_signs_in(client, fresh):
    code = fresh.new_setup_code()

    response = client.post("/setup/", form_data(code))

    assert response.status_code == 302
    assert response.url == "/"
    admin = get_user_model().objects.get(username="admin")
    assert admin.is_superuser and admin.is_staff and admin.check_password(PASSWORD)
    fresh.refresh_from_db()
    assert fresh.is_set_up
    assert fresh.time_zone == "Europe/Brussels"
    assert fresh.setup_code_hash == ""
    assert client.session["_auth_user_id"] == str(admin.pk)
    assert client.get("/").status_code == 200


@pytest.fixture
def another_submit_finishes_first(monkeypatch):
    """A double-click: the first submit sets Doger up while this one is checking its form."""
    def finish_first(username):
        real_is_valid = SetupForm.is_valid

        def is_valid(form):
            valid = real_is_valid(form)
            get_user_model().objects.create_superuser(username, password=PASSWORD)
            InstanceSettings.objects.filter(pk=1).update(setup_completed_at=timezone.now(), setup_code_hash="")
            return valid

        monkeypatch.setattr(SetupForm, "is_valid", is_valid)
    return finish_first


@pytest.mark.parametrize("first, second", [("admin", "root"), ("admin", "admin")])
def test_a_second_submit_of_the_setup_page_creates_no_second_admin(client, fresh, another_submit_finishes_first,
                                                                  first, second):
    another_submit_finishes_first(first)

    response = client.post("/setup/", form_data(fresh.new_setup_code(), username=second))

    assert response.status_code == 302
    assert list(get_user_model().objects.values_list("username", flat=True)) == [first]
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db(transaction=True)
def test_the_password_is_hashed_before_the_transaction(client, fresh, monkeypatch):
    # With SQLite a transaction holds the only write lock: hashing in it made other writes wait.
    real_encode = PBKDF2PasswordHasher.encode

    def encode(hasher, *args, **kwargs):
        assert not connection.in_atomic_block, "the password was hashed inside the setup's transaction"
        return real_encode(hasher, *args, **kwargs)

    monkeypatch.setattr(PBKDF2PasswordHasher, "encode", encode)

    response = client.post("/setup/", form_data(fresh.new_setup_code()))

    assert response.status_code == 302
    assert get_user_model().objects.get(username="admin").check_password(PASSWORD)


def test_setup_page_is_gone_once_done(client, fresh):
    client.post("/setup/", form_data(fresh.new_setup_code()))

    assert client.get("/setup/").status_code == 404


def test_code_accepts_lowercase_and_no_dash(client, fresh):
    code = fresh.new_setup_code()

    client.post("/setup/", form_data(code.replace("-", "").lower()))

    assert get_user_model().objects.filter(username="admin").exists()


@pytest.mark.parametrize("overrides, field", [
    ({"setup_code": "AAAA-AAAA"}, "setup_code"),
    ({"password2": "something else entirely"}, "password2"),
    ({"password1": "short", "password2": "short"}, "password1"),
    ({"password1": "password1234", "password2": "password1234"}, "password1"),
    ({"time_zone": "Mars/Olympus"}, "time_zone"),
    ({"username": ""}, "username"),
])
def test_invalid_setup_is_refused(client, fresh, overrides, field):
    code = fresh.new_setup_code()

    response = client.post("/setup/", form_data(code, **overrides))

    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert not get_user_model().objects.exists()
    fresh.refresh_from_db()
    assert not fresh.is_set_up


def test_setup_code_command_prints_a_new_code_and_replaces_the_old_one(fresh, capsys):
    old = fresh.new_setup_code()

    call_command("setup_code")

    new = capsys.readouterr().out.strip().removeprefix("Setup code: ")
    fresh.refresh_from_db()
    assert fresh.check_setup_code(new)
    assert not fresh.check_setup_code(old)


def test_setup_code_command_refuses_once_set_up(instance_is_set_up):
    with pytest.raises(CommandError):
        call_command("setup_code")


def test_the_instance_time_zone_applies_to_every_request(instance_is_set_up):
    instance_is_set_up.time_zone = "Europe/Brussels"
    instance_is_set_up.save()
    seen = {}

    def view(request):
        seen["tz"] = timezone.get_current_timezone_name()
        return None

    InstanceMiddleware(view)(RequestFactory().get("/"))

    assert seen["tz"] == "Europe/Brussels"
    assert timezone.get_current_timezone_name() == "UTC"  # reset after the request


@pytest.mark.parametrize("path", ["/healthzz", "/healthz/anything"])
def test_only_the_healthcheck_itself_skips_setup(client, fresh, path):
    # Any path starting with /healthz skipped the setup redirect.
    assert client.get("/healthz").status_code == 200
    response = client.get(path)

    assert response.status_code == 302 and response.url == "/setup/"
