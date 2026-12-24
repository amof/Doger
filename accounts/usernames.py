"""Usernames are the same whatever their capitals: phones like to start them with one."""

from gear.models import folded

from .models import User


def taken(username):
    wanted = folded(User.normalize_username(username))
    return any(folded(name) == wanted for name in User.objects.values_list("username", flat=True).iterator())


def stored(username):
    """The username as its User has it, for one typed at sign-in.

    Older Users may have usernames that differ by capitals alone: then only the exact one finds its User.
    """
    wanted = folded(username)
    same = [name for name in User.objects.values_list("username", flat=True).iterator() if folded(name) == wanted]
    return same[0] if len(same) == 1 else username
