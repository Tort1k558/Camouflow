"""Prices as real shops write them, copied from their pages on 30 December 2026."""
import pytest

from app.services.steps.numbers import read_number


@pytest.mark.parametrize("text,value", [("43\u2009990\u2009₽", 43990), ("202\u2009764\u2009₽", 202764), ("90\u2006892", 90892), ("1\u2006203\u2006223\n\u2006₽", 1203223),
                                        ("62 999\u00a0₽", 62999), ("3\u00a0289\u00a0₽", 3289), ("1\u202f299,50\u202f€", 1299.5), ("€1,299.00", 1299), ("от 8\u2009776\u2009₽ в мес", 8776)])
def test_every_space_between_thousands(text, value):
    assert read_number(text) == value


def test_two_prices_are_still_not_one():
    with pytest.raises(ValueError, match="several numbers"):
        read_number("43\u2009990\u2009₽ 47\u2009990\u2009₽")
