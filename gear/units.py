"""Weights are stored in grams; Users see them in metric or imperial (ticket 04)."""

from decimal import ROUND_HALF_UP, Decimal

GRAMS_PER_OUNCE = Decimal("28.349523125")
OUNCES_PER_POUND = 16

METRIC, IMPERIAL = "metric", "imperial"


def format_weight(grams, units=METRIC):
    """794 g · 1.24 kg · 28.0 oz · 1.75 lb"""
    if grams is None or grams == "":
        return ""
    grams = Decimal(grams)
    if units == IMPERIAL:
        ounces = grams / GRAMS_PER_OUNCE
        if ounces >= OUNCES_PER_POUND:
            return f"{ounces / OUNCES_PER_POUND:.2f} lb"
        return f"{ounces:.1f} oz"
    if grams >= 1000:
        return f"{grams / 1000:.2f} kg"
    return f"{grams:.0f} g"


def unit_label(units):
    return "oz" if units == IMPERIAL else "g"


def to_display(grams, units):
    """Value shown in a weight input: grams, or ounces with one decimal."""
    if grams is None:
        return None
    if units == IMPERIAL:
        return (Decimal(grams) / GRAMS_PER_OUNCE).quantize(Decimal("0.1"), ROUND_HALF_UP)
    return int(grams)


def to_grams(value, units):
    """Value typed in a weight input, back to whole grams."""
    value = Decimal(value)
    if units == IMPERIAL:
        value *= GRAMS_PER_OUNCE
    return int(value.quantize(Decimal("1"), ROUND_HALF_UP))


CURRENCIES = {"EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF ", "CAD": "CA$", "AUD": "A$", "SEK": "SEK ", "NOK": "NOK "}


def format_money(amount, currency="EUR"):
    if amount is None or amount == "":
        return "–"
    amount = Decimal(amount)
    symbol = CURRENCIES.get(currency, currency + " ")
    if amount == amount.to_integral_value():
        return f"{symbol}{amount:,.0f}"
    return f"{symbol}{amount:,.2f}"
