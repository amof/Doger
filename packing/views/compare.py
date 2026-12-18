"""Two Pack Lists side by side. The page changes nothing."""

from django.shortcuts import get_object_or_404, render

from doger.params import int_param

from ..comparison import compare
from ..models import PackList


def compare_lists(request):
    """?from= is the list on the left, where the User comes from; ?to= the other one, asked for when missing."""
    lists = list(request.user.pack_lists.all())
    left = get_object_or_404(PackList, pk=int_param(request.GET.get("from")), owner=request.user)
    others = [p for p in lists if p != left]
    to = int_param(request.GET.get("to"))
    if to is not None and to != left.pk:
        right = get_object_or_404(PackList, pk=to, owner=request.user)
    else:
        right = others[0] if len(others) == 1 else None
    comparison = None
    if right:
        comparison = compare(*(list(p.entries.select_related("gear_item__category")) for p in (left, right)))
    return render(request, "packing/compare.html", {
        "nav": "lists", "left": left, "right": right, "comparison": comparison, "units": request.user.units,
        "left_choices": [p for p in lists if p != right], "right_choices": others,
    })
