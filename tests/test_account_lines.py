"""Lists of accounts as sellers give them."""
import pytest

from app.services.account_lines import read, rows
from app.utils.parsing import parse_account_line

KEY = "JBSWY3DPEHPK3PXP"


@pytest.mark.parametrize("line,columns", [
    ("a@b.com:qwerty", ["email", "password"]), ("a@b.com;qwerty;" + KEY, ["email", "password", "secret_key"]), ("login1:qwerty", ["name", "password"]),
    ("login1|qwerty|a@b.com|mailpass", ["name", "password", "email", "extra"]), ("a@b.com\tqwerty\t" + KEY + "\tnote\tmore", ["email", "password", "secret_key", "extra", "extra2"]),
    ("a@b.com:qwerty:https://2fa.example.com/x", ["email", "password", "twofa_url"]), ("only-a-name", ["name"]), ("a@b.com;qwerty;JBSW Y3DP EHPK 3PXP", ["email", "password", "secret_key"])])
def test_the_order_is_recognised(line, columns):
    found = read(line + "\n\n" + line.replace("a@b", "c@d").replace("login1", "login2").replace("only", "other"))
    assert found["columns"] == columns and found["count"] == 2 and found["wrong"] == []


def test_the_template_is_what_the_import_reads():
    line = "a@b.com;p;w:d;" + KEY
    assert parse_account_line("a@b.com;pass:1;" + KEY, read("a@b.com;pass:1;" + KEY)["template"]) == {"email": "a@b.com", "password": "pass:1", "secret_key": KEY}
    assert read(line)["columns"][0] == "email"


def test_lines_that_do_not_fit_are_named():
    found = read("a@b.com:1\n\nc@d.com:2\nthanks for buying: come again: bye\ne@f.com:3")
    assert found["columns"] == ["email", "password"] and found["wrong"] == [4] and found["count"] == 4


@pytest.mark.parametrize("text", ["", "  \n ", "a:b\nc:d:e\nf:g:h:i\nj"])
def test_not_understood(text):
    assert read(text)["template"] == ""


@pytest.mark.parametrize("tail, proxy", [
    (":192.0.2.5:8000:u:p", "192.0.2.5:8000:u:p"), (":192.0.2.5:8000", "192.0.2.5:8000"), (";192.0.2.5:8000:u:p", "192.0.2.5:8000:u:p"), (";192.0.2.5;8000;u;p", "192.0.2.5:8000:u:p"),
    (":u:p@192.0.2.5:8000", "u:p@192.0.2.5:8000"), ("|socks5://u:p@proxy.example.com:1080", "socks5://proxy.example.com:1080:u:p"), ("\tproxy.example.com:1080:u:p", "proxy.example.com:1080:u:p")])
def test_the_proxy_of_an_account_is_not_other_data(tail, proxy):
    from app.services.proxy_text import proxy_fields

    divider = tail[0] if tail[0] in ";|\t" else ":"
    line = f"a@b.com{divider}qwerty{tail}"
    found = read(line)
    assert found["columns"] == ["email", "password"] and found["proxies"] == 1 and found["lost"] == 0
    (_, kept, account, value, _), = rows(line)
    assert kept == line and proxy_fields(value) == proxy_fields(proxy) and parse_account_line(account, found["template"]) == {"email": "a@b.com", "password": "qwerty"}


@pytest.mark.parametrize("line", ["a@b.com:qwerty", "login1:qwerty:a@b.com:mailpass", "a@b.com:qwerty:https://2fa.example.com/x", "a@b.com:qwerty:192.0.2.500:8000", "192.0.2.5:8000:u:p"])
def test_ordinary_data_is_not_a_proxy(line):
    assert read(line)["proxies"] == 0


def test_a_proxy_that_is_not_at_the_end_is_told():
    assert read("192.0.2.5:8000:u:p:a@b.com:qwerty")["lost"] == 1


def test_numbers_and_titles_of_a_list_are_not_accounts():
    found = read("1. a@b.com:x\n2. c@d.com:y")
    assert found["columns"] == ["email", "password"] and [row[2] for row in rows("1. a@b.com:x\n2. c@d.com:y")] == ["a@b.com:x", "c@d.com:y"]
    titled = "Почта\tПароль\na@b.com\tx"
    assert read(titled)["count"] == 1 and [row[0] for row in rows(titled)] == [2]
    assert read("a@b.com|x|jbsw y3dp ehpk 3pxp")["columns"][2] == "secret_key"


COOKIES = '[{"name":"sid","value":"a:b;c","domain":".a.example","path":"/","expires":4102444800}]'


@pytest.mark.parametrize("coded", [False, True])
@pytest.mark.parametrize("line", ["a@b.com:qwerty:{}", "a@b.com:qwerty:{}:192.0.2.5:8000:u:p", "a@b.com|qwerty|{}", "{};a@b.com;qwerty"])
def test_cookies_inside_a_line_are_taken_out(line, coded):
    import base64

    inside = base64.b64encode(COOKIES.encode()).decode().rstrip("=") if coded else COOKIES
    found = read(line.replace("{}", inside))
    assert found["columns"] == ["email", "password"] and found["signins"] == 1 and found["dead"] == 0 and found["proxies"] == ("192" in line)
    (_, _, account, _, cookies), = rows(line.replace("{}", inside))
    assert cookies == COOKIES and parse_account_line(account, found["template"]) == {"email": "a@b.com", "password": "qwerty"}


def test_dead_and_broken_cookies_are_told():
    assert read("a@b.com:x:" + COOKIES.replace("4102444800", "1000000000"))["dead"] == 1
    assert read('a@b.com:x:[{"name":"sid","value":')["template"] == ""  # cut off: not guessed


def test_one_proxy_in_several_lines_is_counted():
    lines = ["a@b.com:x:192.0.2.5:8000:u:p", "c@d.com:y:u:p@192.0.2.5:8000", "e@f.com:z:192.0.2.6:8000:u:p"]
    assert read("\n".join(lines))["shared"] == 2 and read(lines[0])["shared"] == 0
