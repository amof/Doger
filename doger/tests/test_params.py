"""Ids and counts typed in addresses and forms may be anything."""

import pytest

from doger.params import int_param


@pytest.mark.parametrize("value, number", [
    ("12", 12), (" 7 ", 7), ("0", 0), ("9" * 18, int("9" * 18)),
    (None, None), ("", None), ("abc", None), ("-3", None), ("1.5", None), ("²", None), ("٣", None), ("9" * 19, None),
])
def test_int_param(value, number):
    assert int_param(value) == number
