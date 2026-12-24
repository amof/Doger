"""Read product details from a manufacturer or shop page (ticket 09)."""

import codecs
import json
import re
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from doger import units as u

_UNIT_GRAMS = {
    "g": Decimal(1), "gr": Decimal(1), "gram": Decimal(1), "grams": Decimal(1), "grm": Decimal(1),
    "kg": Decimal(1000), "kgm": Decimal(1000), "kilogram": Decimal(1000), "kilograms": Decimal(1000),
    "oz": u.GRAMS_PER_OUNCE, "onz": u.GRAMS_PER_OUNCE, "ounce": u.GRAMS_PER_OUNCE, "ounces": u.GRAMS_PER_OUNCE,
    "lb": u.GRAMS_PER_OUNCE * 16, "lbs": u.GRAMS_PER_OUNCE * 16, "lbr": u.GRAMS_PER_OUNCE * 16,
    "pound": u.GRAMS_PER_OUNCE * 16, "pounds": u.GRAMS_PER_OUNCE * 16,
}
# Above this a weight or price is a page error; it would not fit the Gear Item form either.
_MAX_AMOUNT = Decimal("9999999.99")
_WEIGHT_TEXT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr|grams?|oz|ounces?|lbs?|pounds?)\b", re.I)
# How deep the page's data is read. Real product pages nest a few levels; a hostile one can nest thousands,
# which JSON parses fine but would exhaust Python's recursion limit here.
_MAX_DEPTH = 20
_MAX_TEXT_DEPTH = 5


# A <meta charset="…"> or <meta http-equiv="Content-Type" content="…; charset=…">, near the start of the page.
_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_.:-]+)""", re.I)
# Browsers read pages labelled with these as Windows-1252, which is what such pages hold (€, curly quotes…).
_READ_AS_WINDOWS_1252 = {"iso8859-1", "ascii"}


def decode(body, charset=""):
    """The text of a page, decoded as a browser would: a UTF-8 BOM, else the charset of the Content-Type header,
    else a <meta> charset in its first 4 KB, else UTF-8."""
    if body.startswith(codecs.BOM_UTF8):
        return body[len(codecs.BOM_UTF8):].decode("utf-8", errors="replace")
    meta = _META_CHARSET.search(body[:4096])
    for label, from_meta in ((charset, False), (meta.group(1).decode("ascii") if meta else "", True)):
        try:
            name = codecs.lookup(label).name if label else ""
            if name.startswith("utf-16") and from_meta:  # a page read as text cannot be UTF-16: browsers use UTF-8
                name = "utf-8"
            if name:
                return body.decode("cp1252" if name in _READ_AS_WINDOWS_1252 else name, errors="replace")
        except (LookupError, ValueError):  # unknown, or not one to read text with, such as "hex"
            continue
    return body.decode("utf-8", errors="replace")


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.ld_json, self.title = {}, [], ""
        self._in_ld = self._in_title = False
        self._buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key and a.get("content") and key not in self.meta:
                self.meta[key] = a["content"].strip()
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_ld, self._buf = True, []
        elif tag == "title":
            self._in_title = True

    def handle_data(self, data):
        if self._in_ld:
            self._buf.append(data)
        elif self._in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
            self.ld_json.append("".join(self._buf))
        elif tag == "title":
            self._in_title = False


def _walk(node, depth=0):
    if depth > _MAX_DEPTH:
        return
    if isinstance(node, list):
        for x in node:
            yield from _walk(x, depth + 1)
    elif isinstance(node, dict):
        yield node
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in node:
                yield from _walk(node[key], depth + 1)


def _is_product(node):
    types = node.get("@type", [])
    types = types if isinstance(types, list) else [types]
    return any(str(t).lower() in ("product", "productgroup") for t in types)


def _text(value, depth=0):
    if depth > _MAX_TEXT_DEPTH:
        return ""
    if isinstance(value, dict):
        return _text(value.get("name") or value.get("url") or value.get("@id"), depth + 1)
    if isinstance(value, list):
        return _text(value[0], depth + 1) if value else ""
    return str(value).strip() if value is not None else ""


def _amount(value):
    """A weight or price written on the page, or None when it is not a real one (NaN, negative, absurdly large)."""
    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation:
        return None
    return number if number.is_finite() and 0 <= number <= _MAX_AMOUNT else None


def _grams(value, unit):
    number = _amount(value)
    factor = _UNIT_GRAMS.get(str(unit or "g").strip().lower())
    return int((number * factor).quantize(Decimal(1))) if number is not None and factor else None


def _weight_from(node):
    weight = node.get("weight")
    if isinstance(weight, list):
        weight = weight[0] if weight else None
    if isinstance(weight, dict):
        return _grams(weight.get("value"), weight.get("unitCode") or weight.get("unitText"))
    if isinstance(weight, (str, int, float)):
        m = _WEIGHT_TEXT.search(str(weight))
        return _grams(m.group(1), m.group(2)) if m else None
    return None


def _price_from(node):
    offers = node.get("offers")
    for offer in _walk(offers) if offers else []:
        price = _amount(offer.get("price") or offer.get("lowPrice"))
        if price is not None:
            return price, _text(offer.get("priceCurrency"))
    return None, ""


def extract(html, page_url):
    """Return what the page says about the product: name, brand, weight_grams, price, currency, image_url."""
    parser = _PageParser()
    parser.feed(html)
    found = {"name": "", "brand": "", "weight_grams": None, "price": None, "currency": "", "image_url": ""}

    for raw in parser.ld_json:
        try:
            data = json.loads(raw)
            product = next((n for n in _walk(data) if _is_product(n)), None)
        except (ValueError, RecursionError):  # broken, or nested too deep to be a real product
            continue
        if product:
            found["name"] = _text(product.get("name"))
            found["brand"] = _text(product.get("brand") or product.get("manufacturer"))
            found["weight_grams"] = _weight_from(product)
            found["price"], found["currency"] = _price_from(product)
            found["image_url"] = _text(product.get("image"))
            break

    m = parser.meta
    found["name"] = found["name"] or m.get("og:title") or m.get("twitter:title") or parser.title.strip()
    found["brand"] = found["brand"] or m.get("product:brand") or m.get("og:brand", "")
    if found["price"] is None and _amount(m.get("product:price:amount")) is not None:
        found["price"] = _amount(m["product:price:amount"])
        found["currency"] = m.get("product:price:currency", "")
    if found["weight_grams"] is None and m.get("product:weight:value"):
        found["weight_grams"] = _grams(m["product:weight:value"], m.get("product:weight:units"))
    found["image_url"] = found["image_url"] or m.get("og:image") or m.get("twitter:image", "")
    if found["image_url"]:
        found["image_url"] = urljoin(page_url, found["image_url"])
    found["source"] = (urlsplit(page_url).hostname or "").removeprefix("www.")
    return found
