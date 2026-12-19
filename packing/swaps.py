"""Which Pack Lists a Gear Item is in, and putting another one in its place in all of them."""

from django.db.models import Count

from .models import PackListEntry


def pack_lists_holding(user):
    """{gear item id: number of Pack Lists it is in}"""
    return dict(PackListEntry.objects.filter(pack_list__owner=user).order_by().values_list("gear_item_id")
                .annotate(Count("pack_list", distinct=True)))


def swap_everywhere(old, new):
    """Put new in old's place in every Pack List; returns the Entries as they were, and the number of lists.

    A list that holds both, to see what a wish would change, keeps new's own Entry and loses old's.
    """
    entries = list(PackListEntry.objects.filter(gear_item=old))
    before = [{"kind": "list_entry", "container": e.pack_list_id, "pk": e.pk, "gear_item": e.gear_item_id,
               "quantity": e.quantity, "worn": e.worn, "consumable": e.consumable} for e in entries]
    there = set(PackListEntry.objects.filter(gear_item=new).values_list("pack_list_id", flat=True))
    for e in entries:  # one by one: a signal has the Planned Treks follow
        if e.pack_list_id in there:
            e.delete()
        else:
            e.gear_item = new
            e.save(update_fields=["gear_item"])
    return before, len({e["container"] for e in before})
