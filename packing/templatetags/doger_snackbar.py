from django import template

register = template.Library()


@register.filter
def undo_url(message):
    """The Undo address a snackbar message carries in its extra tags (ticket 26), or ""."""
    for tag in (message.extra_tags or "").split():
        if tag.startswith("undo="):
            return tag.removeprefix("undo=")
    return ""
