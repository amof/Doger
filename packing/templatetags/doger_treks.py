"""PROTOTYPE (see packing/outings.py): the Trek at hand, on every page."""

from django import template

from packing.outings import trek_at_hand as _trek_at_hand

register = template.Library()


@register.simple_tag
def trek_at_hand(user):
    return _trek_at_hand(user)
