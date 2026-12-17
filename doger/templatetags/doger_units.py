from django import template

from doger import units as u

register = template.Library()


@register.filter
def weight(grams, units=u.METRIC):
    """{{ item.weight_grams|weight:user.units }} → 794 g / 28.0 oz"""
    return u.format_weight(grams, units or u.METRIC)


@register.filter
def money(amount, currency="EUR"):
    """{{ item.price|money:user.currency }} → €260"""
    return u.format_money(amount, currency or "EUR")


@register.filter
def unit_label(units):
    return u.unit_label(units)
