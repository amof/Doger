"""Weights are stored in grams; Users see them in metric or imperial (ticket 04)."""

from decimal import ROUND_HALF_UP, Decimal

from django.utils.formats import number_format
from django.utils.translation import pgettext

GRAMS_PER_OUNCE = Decimal("28.349523125")
OUNCES_PER_POUND = 16

METRIC, IMPERIAL = "metric", "imperial"


def _number(value, places, grouping=False):
    """1.24, or 1,24 in the languages that write it so; with grouping 1,234.50, 1 234,50 or 1.234,50."""
    return number_format(f"{value:.{places}f}", places, use_l10n=True, force_grouping=grouping)


def format_weight(grams, units=METRIC):
    """794 g · 1.24 kg · 28.0 oz · 1.75 lb, with the decimal separator of the language in use"""
    if grams is None or grams == "":
        return ""
    grams = Decimal(grams)
    if units == IMPERIAL:
        ounces = grams / GRAMS_PER_OUNCE
        if ounces >= OUNCES_PER_POUND:
            return f"{_number(ounces / OUNCES_PER_POUND, 2)} lb"
        return f"{_number(ounces, 1)} oz"
    if grams >= 1000:
        return f"{_number(grams / 1000, 2)} kg"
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
    """€1,234.50, or as the language in use writes it: 1 234,50 €"""
    if amount is None or amount == "":
        return "–"
    amount = Decimal(amount)
    symbol = CURRENCIES.get(currency, currency + " ")
    number = _number(amount, 0 if amount == amount.to_integral_value() else 2, grouping=True)
    # Translators: where the currency goes; with a space between the two, make it a no-break space.
    pattern = pgettext("price", "%(symbol)s%(amount)s")
    if pattern != "%(symbol)s%(amount)s":
        symbol = symbol.strip()  # the pattern has its own space
    return pattern % {"symbol": symbol, "amount": number}
