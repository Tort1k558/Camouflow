"""Prices are numbers in Excel, with their currency; phones, articles and words stay text."""
import re
import zipfile

import pytest

from app.services import workbook


@pytest.mark.parametrize("text,value,shape", [
    ("45\u00a0539 ₽", 45539, '#,##0\\ "₽"'), ("43\u2009990\u2009₽", 43990, '#,##0\\ "₽"'), ("€1,299.50", 1299.5, '"€"#,##0.00'), ("1 299,50 zł", 1299.5, '#,##0.00\\ "zł"'),
    ("$20", 20, '"$"#,##0'), ("90\u2006892", 90892, "#,##0"), ("1 500 руб.", 1500, '#,##0\\ "руб."')])
def test_a_price(text, value, shape):
    assert workbook._price(text) == (value, shape)


@pytest.mark.parametrize("text", ["8 800 555", "+7 900 123-45-67", "1711124944", "007", "Нет в наличии", "от 8 776 ₽", "100 ₽ 80 ₽", "12:30", "1.2.3", "", "₽", "192.0.2.1", "2026-12-30", "10 ₽/шт", "$5 €"])
def test_not_a_price(text):
    assert workbook._price(text) is None


def test_the_book_names_every_shape_once(tmp_path):
    place = tmp_path / "a.xlsx"
    workbook.write(place, ["Price"], [["45 539 ₽"], ["10 ₽"], ["€5"], ["8 800 555"], ["7"]])
    with zipfile.ZipFile(place) as book:
        sheet, styles = book.read("xl/worksheets/sheet1.xml").decode(), book.read("xl/styles.xml").decode()
    assert re.findall(r'<c r="A(\d)" s="(\d)"><v>([^<]+)', sheet) == [("2", "4", "45539"), ("3", "4", "10"), ("4", "5", "5")]
    assert 'numFmts count="3"' in styles and 'cellXfs count="6"' in styles and styles.count("<xf ") + styles.count("<xf/") == 7
