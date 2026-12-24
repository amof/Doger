"""Wrong passwords for one account are limited, on Doger's sign-in page and on the admin's."""

import pytest

from accounts import throttle

PASSWORD = "correct horse battery staple"


@pytest.fixture
def local_admin(django_user_model):
    return django_user_model.objects.create_superuser("admin", "", PASSWORD)


def _guess(client, url, password, username="admin"):
    return client.post(url, {"username": username, "password": password})


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/auth/login/", "/admin/login/"])
def test_after_too_many_wrong_passwords_even_the_right_one_is_refused(client, local_admin, url):
    for _ in range(throttle.LIMIT):
        assert str(throttle.MESSAGE) not in _guess(client, url, "nope").content.decode()

    response = _guess(client, url, PASSWORD)

    assert str(throttle.MESSAGE) in response.content.decode()
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_the_limit_counts_both_pages_and_ignores_case(client, local_admin):
    for i in range(throttle.LIMIT):
        _guess(client, "/auth/login/" if i % 2 else "/admin/login/", "nope", username="ADMIN" if i % 2 else "admin")

    assert throttle.locked("admin")


@pytest.mark.django_db
def test_a_right_password_before_the_limit_starts_the_count_again(client, local_admin):
    for _ in range(throttle.LIMIT - 1):
        _guess(client, "/auth/login/", "nope")
    assert _guess(client, "/auth/login/", PASSWORD).status_code == 302
    client.logout()

    for _ in range(throttle.LIMIT - 1):
        _guess(client, "/auth/login/", "nope")

    assert not throttle.locked("admin")
    assert _guess(client, "/auth/login/", PASSWORD).status_code == 302


@pytest.mark.django_db
def test_other_accounts_are_not_locked(client, local_admin, django_user_model):
    django_user_model.objects.create_superuser("second", "", PASSWORD)
    for _ in range(throttle.LIMIT):
        _guess(client, "/auth/login/", "nope")

    assert _guess(client, "/auth/login/", PASSWORD, username="second").status_code == 302


@pytest.mark.django_db
def test_the_lock_ends_with_the_window(client, local_admin, monkeypatch):
    for _ in range(throttle.LIMIT):
        _guess(client, "/auth/login/", "nope")
    assert throttle.locked("admin")

    import time
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + throttle.WINDOW + 1)

    assert _guess(client, "/auth/login/", PASSWORD).status_code == 302


@pytest.mark.django_db
def test_usernames_that_differ_by_capitals_alone_are_counted_apart(client, local_admin, django_user_model):
    django_user_model.objects.create_superuser("Admin", "", PASSWORD)
    for _ in range(throttle.LIMIT - 1):
        _guess(client, "/auth/login/", "nope")

    assert _guess(client, "/auth/login/", PASSWORD, username="Admin").status_code == 302
    client.logout()
    _guess(client, "/auth/login/", "nope")

    assert throttle.locked("admin") and not throttle.locked("Admin")
