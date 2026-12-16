"""First sign-in creates the User; later sign-ins find it by issuer + subject."""

import pytest

from accounts.models import User
from accounts.oidc import provision_user

ISSUER = "https://auth.example.org/application/o/doger/"


def claims(**overrides):
    base = {
        "iss": ISSUER, "sub": "abc123", "preferred_username": "julien",
        "email": "julien@example.org", "name": "Julien D.", "given_name": "Julien", "family_name": "D.",
    }
    return {**base, **overrides}


@pytest.mark.django_db
def test_first_sign_in_creates_a_user_from_the_claims():
    user = provision_user(claims())

    assert user.username == "julien"
    assert user.email == "julien@example.org"
    assert user.display_name == "Julien D."
    assert (user.oidc_issuer, user.oidc_subject) == (ISSUER, "abc123")
    assert not user.has_usable_password()


@pytest.mark.django_db
def test_later_sign_in_reuses_the_user_even_when_email_and_username_change():
    first = provision_user(claims())

    again = provision_user(claims(email="new@example.org", preferred_username="jd", name="JD"))

    assert again.pk == first.pk
    assert User.objects.count() == 1
    assert again.email == "new@example.org"
    assert again.display_name == "JD"
    assert again.username == "julien"  # chosen once, then kept


@pytest.mark.django_db
def test_same_subject_from_another_issuer_is_another_user():
    a = provision_user(claims())
    b = provision_user(claims(iss="https://other.example.org/"))

    assert a.pk != b.pk


@pytest.mark.django_db
def test_username_clash_gets_a_suffix():
    User.objects.create(username="julien")

    user = provision_user(claims())

    assert user.username == "julien-2"


@pytest.mark.django_db
def test_falls_back_to_email_then_subject_for_the_username():
    assert provision_user(claims(sub="s1", preferred_username="")).username == "julien"
    assert provision_user(claims(sub="s2", preferred_username="", email="")).username == "s2"


@pytest.mark.django_db
def test_claims_without_subject_are_refused():
    with pytest.raises(ValueError):
        provision_user(claims(sub=""))


@pytest.mark.django_db
def test_claims_sent_as_null_count_as_empty():
    user = provision_user(claims(email=None, given_name=None, family_name=None, preferred_username=None))

    assert user.username == "abc123"
    assert (user.email, user.first_name, user.last_name) == ("", "", "")
