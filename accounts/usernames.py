"""Usernames are the same whatever their capitals: phones like to start them with one."""

from doger.names import folded

from .models import User


def _key(username):
    """The stored ones too: those from authentik were once kept as it sent them, with accents apart."""
    return folded(User.normalize_username(username))


def alike(username, others_than=None):
    """The usernames that are this one or differ from it by capitals alone; others_than: a User to leave out."""
    wanted = _key(username)
    names = User.objects.exclude(pk=others_than and others_than.pk).values_list("username", flat=True)
    return [name for name in names.iterator() if _key(name) == wanted]


def taken(username, others_than=None):
    return bool(alike(username, others_than))


def stored(username):
    """The username as its User has it, for one typed at sign-in.

    Older Users may have usernames that differ by capitals alone: then only the exact one finds its User.
    """
    same = alike(username)
    return same[0] if len(same) == 1 else username
