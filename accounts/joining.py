"""How someone becomes a Local User, with an Invitation or by registering while the Local Admin allows it, and
how one who forgot their password chooses another."""

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils.translation import gettext as _

from instance.models import InstanceSettings

from . import usernames
from .models import User


class CannotJoin(Exception):
    """What to tell the person."""


class LinkGone(Exception):
    """The Invitation or the link to reset a password was used, revoked or replaced meanwhile, or is too old."""


def join(username, password, invitation=None):
    """Create the Local User. The form was checked before, outside the transaction: what may have changed
    since is checked again now that this one is the only one writing."""
    password = make_password(password)  # a good part of a second: not while holding SQLite's write lock
    with transaction.atomic():
        if invitation:
            if not invitation.use():
                raise LinkGone
        elif not InstanceSettings.load().count_registration():
            raise CannotJoin(_("Too many people registered in the last hour. Try again later."))
        if usernames.taken(username):
            raise CannotJoin(_("This username is already taken."))
        return User.objects.create(username=User.normalize_username(username), password=password)


def reset_password(reset, password):
    """Give the User of this link their new password, which ends the sessions they had. Return that User."""
    password = make_password(password)  # as in join()
    with transaction.atomic():
        if not reset.use():
            raise LinkGone
        user = User.objects.get(pk=reset.user_id)  # again: they may have been disabled or made an admin since
        if not user.may_reset_password:
            raise LinkGone
        user.password = password
        user.save(update_fields=["password"])
        return user
