from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def weight(grams):
    """Format a weight stored in grams: 794 g, 1.24 kg."""
    if grams is None or grams == "":
        return ""
    grams = int(grams)
    if grams >= 1000:
        return f"{grams / 1000:.2f} kg"
    return f"{grams} g"


@register.filter
def money(amount):
    """Format a price in euros (the currency preference arrives with ticket 04)."""
    if amount is None or amount == "":
        return "–"
    amount = Decimal(amount)
    if amount == amount.to_integral_value():
        return f"€{amount:,.0f}"
    return f"€{amount:,.2f}"
