"""Where one lands: Pack Lists and Treks at the left, the chosen one at the right."""

from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from doger.params import int_param

from ..forms import PackListForm
from ..overview import Overview


def _page(request, overview, **context):
    return render(request, "packing/overview.html", {
        "nav": "lists", "overview": overview, "units": request.user.units, "form": PackListForm(),
        "next": True,  # no Trek at hand in the top bar: this page shows it
        **context})


def lists(request):
    """Pack Lists: the one asked for (?list=), or the one of the next Trek. A POST makes a new one."""
    form = PackListForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        pack_list = form.save(commit=False)
        pack_list.owner = request.user
        pack_list.save()
        return redirect("packing:edit", pk=pack_list.pk)
    overview = Overview(request.user)
    line = overview.line(int_param(request.GET.get("list"))) or next(iter(overview.lists), None)
    return _page(request, overview, line=line, outings=line.outings if line else None, form=form)


def treks(request):
    """Treks: one (?trek=), or all by year; other pages open it on a Gear Item or a year."""
    overview, pk = Overview(request.user), int_param(request.GET.get("trek"))
    if pk is not None:
        panel = overview.panel(pk)
        if panel is None:
            raise Http404("No such Trek.")
        return _page(request, overview, panel=panel)
    line = overview.line(int_param(request.GET.get("list")))
    if line:  # an address from before lists had their Treks beside them
        return redirect(f"{reverse('packing:index')}?list={line.pack_list.pk}")
    item = request.user.gear_items.filter(pk=int_param(request.GET.get("gear")) or 0).first()
    year = int_param(request.GET.get("year"))
    return _page(request, overview, outings=overview.having(item, year), item=item, year=year)
