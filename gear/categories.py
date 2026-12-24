"""The Categories of a User by name, for gear that comes from elsewhere: a LighterPack list or an Archive."""

from .models import Category, category_key


class Categories:
    """Read once, then kept up to date: finding one takes no query."""

    def __init__(self, owner):
        self.owner = owner
        self.added = []  # those add() made
        self._by_key = {}
        for category in owner.categories.all():
            self._by_key.setdefault(category_key(category.name), category)

    def find(self, name):
        """The Category of this name, whatever its capitals or the language of a default one; None without one."""
        return self._by_key.get(category_key(name))

    def find_or_add(self, name):
        """The same; without one, a new Category, the last in their order."""
        found = self.find(name)
        if found is None:
            found = self._by_key[category_key(name)] = Category.add_last(self.owner, name)
            self.added.append(found)
        return found
