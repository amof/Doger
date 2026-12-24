"""Names, as Doger compares them: usernames, and those of Gear Items, Categories, Pack Lists…"""


def folded(name):
    """A name as compared ignoring case, for every letter: SQLite's iexact and LOWER() fold ASCII letters only,
    so "Équipement" and "équipement" differ there. Compare names with this, in Python."""
    return name.casefold()
