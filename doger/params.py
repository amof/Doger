"""Reading ids and counts typed in addresses and forms, which may be anything."""

# Ids above this do not fit a database integer; nobody has that many of anything.
_MAX_DIGITS = 18


def int_param(value):
    """'12' → 12; '', 'abc', '-3', '²' or a number too large for the database → None."""
    value = (value or "").strip()
    if value.isascii() and value.isdigit() and len(value) <= _MAX_DIGITS:
        return int(value)
    return None
