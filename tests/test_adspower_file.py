"""The text file of AdsPower, written as help.adspower.com/docs/Bulk-Create describes it."""
import json
import time

import pytest

from app.services import adspower_file, move_in
from app.ui.bridge.profiles import ProfilesBridge

COOKIE = json.dumps([{"name": "abc", "value": "x", "domain": "www.facebook.com", "path": "/", "httpOnly": False, "secure": False, "session": True, "expires": int(time.time()) + 9999, "sameSite": "unspecified"}])
STARS = "************************************"
FILE = f"""name=name1
remark=content1
tab=https://mail.google.com/mail,https://www.adspower.com/download
platform=facebook.com
username=abcde@gmail.com
password=123456789
fakey=BRMSC5DYAMJKCFTJRUK6TUKGQ4GVILOO
cookie={COOKIE}
proxytype=http
ipchecker=ip-api
proxy=192.168.0.1:8000:myproxy:pass:w@rd
proxyurl=http://refresh.url
{STARS}
name=name1
platform=facebook.com
cookie=c_user=1; xs=2=3
proxytype=socks5
proxy=[1234:abcd:a11:0:0:0:0:e13]:8000:myproxy:password
{STARS}
name=No proxy
proxytype=noproxy
{STARS}
name=Brand
proxytype=luminati
{STARS}
acc_id=77
proxytype=https
proxy=203.0.113.5:3128
cookie=.shop.example\tTRUE\t/\tTRUE\t{int(time.time()) + 9999}\ta\t1
.shop.example\tTRUE\t/\tFALSE\t0\tb\t2
"""


def read(tmp_path, text, existing=()):
    path = tmp_path / "export.txt"
    path.write_text(text, encoding="utf-8")
    return move_in.read([path], ProfilesBridge._cookie_draft, existing, lambda value: bool(ProfilesBridge._parse_proxy_value(value)))


def test_all_profiles_of_the_file(tmp_path):
    rows = read(tmp_path, FILE)
    assert [row["name"] for row in rows] == ["name1", "name1 2", "No proxy", "Brand", "AdsPower 77"]
    assert [bool(row["problem"]) for row in rows] == [False, False, False, True, False] and "proxy" in rows[3]["problem"]
    assert [[(c["name"], c["domain"]) for c in row["cookies"]] for row in rows] == [[("abc", "www.facebook.com")], [("c_user", ".facebook.com"), ("xs", ".facebook.com")], [], [], [("a", ".shop.example"), ("b", ".shop.example")]]
    assert rows[1]["cookies"][1]["value"] == "2=3"


def test_proxies_come_along_and_a_written_one_wins(tmp_path):
    rows = read(tmp_path, FILE)
    given = move_in.with_proxies(rows, "", ProfilesBridge._parse_proxy_value)
    first = given["name1"]
    assert (first["proxy_scheme"], first["proxy_host"], str(first["proxy_port"]), first["proxy_user"], first["proxy_password"]) == ("http", "192.168.0.1", "8000", "myproxy", "pass:w@rd")
    assert set(given) == {"name1", "name1 2", "AdsPower 77"} and "e13" in given["name1 2"]["proxy_host"]
    assert [row["link"] for row in rows] == ["http://refresh.url", "", "", "", ""]
    assert move_in.with_proxies(rows, "name1;203.0.113.9:1080", ProfilesBridge._parse_proxy_value)["name1"]["proxy_host"] == "203.0.113.9"


@pytest.mark.parametrize("record", [{"proxytype": "ssh", "proxy": "1.2.3.4:22:a:b"}, {"proxytype": "http"}, {"proxytype": "socks5", "proxy": "somewhere"}, {"proxyid": "15"}, {"proxytype": "luminati", "proxy": "1.2.3.4:22"}])
def test_a_proxy_is_never_left_out_silently(record):
    with pytest.raises(ValueError):
        adspower_file.proxy_of(record)


def test_without_dividing_lines_and_what_is_not_this_file():
    assert [row["name"] for row in adspower_file.records("acc_id=1\nname=a\nproxytype=noproxy\nacc_id=2\nname=b\nproxytype=noproxy")] == ["a", "b"]
    assert not adspower_file.looks_like(COOKIE) and not adspower_file.looks_like("# Netscape HTTP Cookie File\n.a.test\tTRUE\t/\tTRUE\t0\tname=\tx") and not adspower_file.looks_like("name=x")


def test_groups_and_remarks_come_along(tmp_path):
    row = read(tmp_path, "name=A\ngroup=Shops\nremark=first line\nsecond line\nproxytype=noproxy\n" + STARS + "\nname=B\nproxytype=noproxy\n")
    assert (row[0]["tag"], row[0]["note"], row[1]["tag"], row[1]["note"]) == ("Shops", "first line\nsecond line", "", "")


def test_an_existing_profile_is_named_as_it_is(tmp_path):
    assert [row["exists"] for row in read(tmp_path, FILE, ["NAME1"])][:2] == [True, False]


def sheet(path, lines):
    from app.services import workbook
    workbook.write(path, lines[0], lines[1:])
    return path


def test_the_excel_export(tmp_path):
    head = ["acc_id", "id", "name", "proxytype", "proxy", "cookie", "password"]
    path = sheet(tmp_path / "export.xlsx", [head, ["1", "j1", "Лавка", "http", "203.0.113.5:3128:u:p", COOKIE, "secret"], ["2", "j2", "007", "noproxy"], [], ["3", "j3", "Long", "noproxy", "", COOKIE[:60]]])
    rows = move_in.read([path], ProfilesBridge._cookie_draft, [], lambda value: bool(ProfilesBridge._parse_proxy_value(value)))
    assert [(row["name"], len(row["cookies"]), bool(row["proxy"]), bool(row["problem"])) for row in rows] == [("Лавка", 1, True, False), ("007", 0, False, False), ("Long", 0, False, True)]
    assert "Text file" in rows[2]["problem"]


def test_a_workbook_as_excel_itself_writes_it(tmp_path):
    import zipfile
    from app.services import sheet_file
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zipfile.ZipFile(tmp_path / "a.xlsx", "w") as book:
        book.writestr("xl/workbook.xml", f'<workbook {main} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="A" sheetId="3" r:id="rId7"/></sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId7" Target="worksheets/sheet3.xml"/></Relationships>')
        book.writestr("xl/sharedStrings.xml", f"<sst {main}><si><t>name</t></si><si><r><t>pro</t></r><r><t>xy</t></r></si></sst>")
        book.writestr("xl/worksheets/sheet3.xml", f'<worksheet {main}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row><row r="2"><c r="B2"><v>5.0</v></c><c r="AA2"><v>7</v></c></row></sheetData></worksheet>')
    rows = sheet_file.rows(tmp_path / "a.xlsx")
    assert rows[0] == ["name", "", "proxy"] and rows[1][1] == "5" and len(rows[1]) == 27 and rows[1][26] == "7"


def test_another_workbook_in_the_folder_does_not_stop_the_rest(tmp_path):
    sheet(tmp_path / "a.xlsx", [["City", "Rain"], ["Berlin", "3"]])
    (tmp_path / "b.xlsx").write_bytes(b"not a zip")
    (tmp_path / "Shop.json").write_text(COOKIE, encoding="utf-8")
    rows = {row["name"]: row for row in move_in.read([tmp_path], ProfilesBridge._cookie_draft, [])}
    assert "not a list" in rows["a"]["problem"] and "cannot be read" in rows["b"]["problem"] and len(rows["Shop"]["cookies"]) == 1 and not rows["Shop"]["problem"]
