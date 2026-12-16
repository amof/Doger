"""Ticket 06: a User edits their Categories."""

from django import forms
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Max
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from doger.params import int_param

from .models import Category


class CategoryNameForm(forms.Form):
    name = forms.CharField(max_length=80)

    def __init__(self, *args, owner, category=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner, self.category = owner, category

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        clash = self.owner.categories.filter(name__iexact=name)
        if self.category:
            clash = clash.exclude(pk=self.category.pk)
        if clash.exists():
            raise forms.ValidationError(f"You already have a Category called “{name}”.")
        return name


def _categories(user):
    return user.categories.annotate(item_count=Count("gear_items"))


def category_list(request):
    form = CategoryNameForm(request.POST or None, owner=request.user)
    if request.method == "POST" and form.is_valid():
        last = request.user.categories.aggregate(m=Max("position"))["m"]
        request.user.categories.create(name=form.cleaned_data["name"], position=(last or 0) + 1)
        messages.success(request, f"Added {form.cleaned_data['name']}.")
        return redirect("gear:categories")
    return render(request, "gear/categories.html", {
        "nav": "gear", "categories": _categories(request.user), "form": form,
    })


@require_POST
def category_rename(request, pk):
    category = get_object_or_404(Category, pk=pk, owner=request.user)
    form = CategoryNameForm(request.POST, owner=request.user, category=category)
    if form.is_valid():
        category.name = form.cleaned_data["name"]
        category.save(update_fields=["name"])
        messages.success(request, f"Renamed to {category.name}.")
    else:
        messages.error(request, " ".join(form.errors["name"]))
    return redirect("gear:categories")


@require_POST
@transaction.atomic
def category_move(request, pk):
    category = get_object_or_404(Category, pk=pk, owner=request.user)
    ordered = list(request.user.categories.all())
    i = ordered.index(category)
    j = i - 1 if request.POST.get("direction") == "up" else i + 1
    if 0 <= j < len(ordered):
        ordered[i], ordered[j] = ordered[j], ordered[i]
        for position, c in enumerate(ordered):
            if c.position != position:
                c.position = position
                c.save(update_fields=["position"])
    return redirect("gear:categories")


def category_delete(request, pk):
    category = get_object_or_404(_categories(request.user), pk=pk)
    others = request.user.categories.exclude(pk=category.pk)
    if not others.exists():
        messages.error(request, "You need at least one Category.")
        return redirect("gear:categories")

    default_target = others.filter(name__iexact="Misc").first() or others.first()
    if request.method == "POST":
        with transaction.atomic():
            if category.item_count:
                target = get_object_or_404(others, pk=int_param(request.POST.get("target")))
                category.gear_items.update(category=target)
                messages.success(request, f"Moved {category.item_count} Gear Items to {target.name} and deleted {category.name}.")
            else:
                messages.success(request, f"Deleted {category.name}.")
            category.delete()
        return redirect("gear:categories")
    return render(request, "gear/category_confirm_delete.html", {
        "nav": "gear", "category": category, "others": others, "default_target": default_target,
    })
