"""A program that cannot start says why, in the language of the person."""
import pytest

from app import start_trouble


def chained(inner):
    try:
        try:
            raise inner
        except OSError as problem:
            raise RuntimeError("Cannot save") from problem
    except RuntimeError as problem:
        return problem


@pytest.mark.parametrize("error, kind", [
    (OSError(28, "No space left on device"), "full"), (chained(OSError(28, "x")), "full"), (PermissionError(13, "x"), "forbidden"),
    (chained(PermissionError(13, "x")), "forbidden"), (RuntimeError("module is not installed"), "other"), (FileNotFoundError(2, "x"), "other"), (KeyError(), "other")])
def test_the_cause_is_found(error, kind):
    assert start_trouble.kind_of(error) == kind
    for russian in (True, False):
        text = start_trouble.words(error, "D:/data", russian, "C:/r.txt")
        assert "{" not in text and ("D:/data" in text) == (kind != "other") and any("а" <= letter <= "я" for letter in text) == russian


def test_the_report_has_the_place_and_no_secrets():
    try:
        raise RuntimeError("proxy socks5://anna:secret77@203.0.113.9:1080")
    except RuntimeError as problem:
        path = start_trouble._report(problem)
    text = open(path, encoding="utf-8").read()
    assert "test_start_trouble.py" in text and "secret77" not in text
