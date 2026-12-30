"""One task for a list of addresses, with one table of all the answers."""
from types import SimpleNamespace

import pytest

from app.services import launch_results, repeats
from app.services.saving_menu import Saved
from app.services.task_inputs import address_input, prepare_recording
from app.ui.bridge.tasks import TasksBridge

START = {"action": "start", "tag": "Start", "_required_inputs": ["page_url", "limit"]}


@pytest.mark.parametrize("url, expected", [("{{page_url}}", "page_url"), ("https://x.example/{{page_url}}", ""), ("https://x.example", ""), ("{{other}}", "")])
def test_only_a_whole_address_can_become_a_list(url, expected):
    assert address_input([START, {"action": "goto", "url": url}]) == expected


def recorded(url="https://shop.example/1"):
    saved = Saved()
    steps = [{"action": "start"}, {"action": "goto", "url": url, "value": url}, *saved.steps("text", "#p", "34 EUR", None), saved.last_step()]
    return [{**step, "tag": f"Step {number}"} for number, step in enumerate(steps)]


def test_the_table_of_a_recording_tells_the_page_only_when_it_changes():
    fixed = prepare_recording(recorded(), [])
    assert "URL" not in fixed[-1]["cells"]
    steps = prepare_recording(recorded(), [{"name": "input_1", "label": "Address", "value": "https://shop.example/1"}])
    assert address_input(steps) == "input_1"
    assert steps[-1]["cells"]["URL"] == "{{input_1}}" and steps[-1]["columns"] == "Time;Profile;Price;URL"


def test_runs_of_one_profile_for_several_addresses_all_count():
    job = {"launch_id": "a" * 32, "launched": 5, "profile": "P", "status": "success"}
    jobs = [{**job, "launch_item": "u1", "launch_place": 1, "created": 1, "status": "failed"}, {**job, "launch_item": "u2", "launch_place": 0, "created": 2}, {**job, "launch_item": "u1", "launch_place": 1, "created": 3}]
    found = launch_results.newest(jobs)
    assert [row["created"] for row in found] == [2, 3]  # in the order of the list; the repeated one counts with its last try
    assert launch_results.summary([{**row, "artifacts": ""} for row in found])["addresses"] == 2
    assert launch_results.summary([{**job, "artifacts": ""}])["addresses"] == 0


def bridge(ready=True):
    asked, told = [], []
    made = SimpleNamespace(_ready=lambda: ready, addressField="page_url", _selected="T", state=SimpleNamespace(notify=told.append),
                           operations=SimpleNamespace(run_addresses=lambda *args: asked.append(args) or True))
    return made, asked, told


def test_a_list_is_cleaned_before_it_runs():
    made, asked, _ = bridge()
    assert TasksBridge.runAddresses(made, ["P"], {"page_url": "", "limit": "5"}, " shop.example/1 \n\nhttps://shop.example/2\nshop.example/1")
    assert asked == [(["P"], "T", {"page_url": "", "limit": "5"}, "page_url", ["https://shop.example/1", "https://shop.example/2"])]


@pytest.mark.parametrize("text, ready", [("", True), ("not an address", True), ("https://ok.example", False)])
def test_a_wrong_list_runs_nothing(text, ready):
    made, asked, _ = bridge(ready)
    assert not TasksBridge.runAddresses(made, ["P"], {}, text) and not asked


def test_addresses_are_counted_in_words():
    from app.ui.language import counted
    assert [counted(n, "address", "en") for n in (1, 2)] == ["1 address", "2 addresses"]
    assert [counted(n, "address", "ru") for n in (1, 3, 5)] == ["1 адрес", "3 адреса", "5 адресов"]


def test_a_repeating_task_keeps_its_list_and_changes_it(tmp_path):
    kept = repeats.Repeats(tmp_path / "repeats.json")
    row = kept.add("w", "T", ["P"], {"page_url": "", "limit": "5"}, 60, "page_url", ["u1", "u2"])
    assert row["addresses"] == ["u1", "u2"] and row["inputs"] == {"page_url": "u1", "limit": "5"}
    kept.change(row["id"], ["P"], {"page_url": "u9", "limit": "5"}, 60)
    changed = repeats.Repeats(tmp_path / "repeats.json").rows[0]
    assert changed["addresses"] == [] and changed["address_field"] == "" and changed["inputs"]["page_url"] == "u9"


def test_every_page_has_an_answer_of_its_own(tmp_path, monkeypatch):
    monkeypatch.setattr(repeats.db, "OUTPUTS_DIR", tmp_path / "outputs")

    def ran(address, price, number):
        place = tmp_path / "outputs" / "runs" / f"run{number}" / "results"
        place.mkdir(parents=True)
        (place / "answers.csv").write_text(f"2026-12-28 10:00:00;P;{price};{address}\n", encoding="utf-8")
        return {"repeat_id": "b" * 32, "status": "success", "profile": "P", "launch_item": address, "artifacts": str(place.parent)}

    assert [repeats.keep(ran(*what)) for what in (("u1", "10 EUR", 1), ("u2", "20 EUR", 2), ("u1", "10 EUR", 3))] == ["", "", ""]
    assert repeats.keep(ran("u2", "15 EUR", 4)) == "15 EUR"
    assert repeats.who({"profile": "P", "launch_item": "u2"}) == "P · u2" and repeats.who({"profile": "P"}) == "P"


def test_the_new_price_is_told_before_a_long_address():
    job = {"profile": "P", "launch_item": "https://shop.example/a-very-long-name-of-a-product?colour=green&size=42"}
    assert repeats.told(job, "15 EUR").startswith("15 EUR · shop.example/a-very")
    assert repeats.told({"profile": "P"}, "15 EUR") == "P: 15 EUR"  # as before for one page


def ran(root, number, name, text, item="", **more):
    place = root / "outputs" / "runs" / f"r{number}" / "results"
    place.mkdir(parents=True)
    (place / name).write_text(text, encoding="utf-8")
    return {"launch_id": "a" * 32, "launched": 1, "launch_item": item, "launch_place": number, "created": number, "profile": "Shop", "status": "success", "artifacts": str(place.parent), **more}


def test_texts_of_several_pages_do_not_take_the_place_of_each_other(tmp_path, monkeypatch):
    monkeypatch.setattr(launch_results.db, "OUTPUTS_DIR", tmp_path / "outputs")
    long = "https://shop.example/" + "a" * 80
    pages = ["https://shop.example/1", "https://shop.example/2", long + "1", long + "2"]
    made = launch_results.collect([ran(tmp_path, n, "page.txt", f"text {n}", item) for n, item in enumerate(pages)])
    assert [path.read_text(encoding="utf-8") for path in made] == ["text 0", "text 1", "text 2", "text 3"]
    assert made[0].name == "page - Shop - shop.example_1.txt"


def test_a_table_tells_the_page_only_when_the_scenario_did_not(tmp_path, monkeypatch):
    monkeypatch.setattr(launch_results.db, "OUTPUTS_DIR", tmp_path / "outputs")
    made = launch_results.collect([ran(tmp_path, n, "tables.csv", f"Product;Price\nLamp{n};{n}4\n", f"https://shop.example/{n}") for n in (1, 2)])
    assert made[0].read_text(encoding="utf-8-sig").splitlines() == ["Profile;URL;Product;Price", "Shop;https://shop.example/1;Lamp1;14", "Shop;https://shop.example/2;Lamp2;24"]
    own = launch_results.collect([ran(tmp_path, n, "prices.csv", f"{n}4;https://shop.example/{n}\n", f"https://shop.example/{n}") for n in (3, 4)])
    assert own[0].read_text(encoding="utf-8-sig").splitlines() == ["Shop;34;https://shop.example/3", "Shop;44;https://shop.example/4"]
    alone = launch_results.collect([ran(tmp_path, n, "tables.csv", "A;B\n1;2\n", profile=f"P{n}") for n in (5, 6)])
    assert alone[0].read_text(encoding="utf-8-sig").splitlines()[0] == "Profile;A;B"  # many profiles, one page: as before


def test_a_repeating_table_tells_the_page_too(tmp_path, monkeypatch):
    monkeypatch.setattr(repeats.db, "OUTPUTS_DIR", tmp_path / "outputs")
    for n in (1, 2):
        repeats.keep(ran(tmp_path, n, "tables.csv", f"Lamp{n};{n}4\n", f"https://shop.example/{n}", repeat_id="c" * 32))
    rows = repeats.tables("c" * 32)[0].read_text(encoding="utf-8-sig").splitlines()
    assert [row.split(";")[1:] for row in rows] == [["Shop", "https://shop.example/1", "Lamp1", "14"], ["Shop", "https://shop.example/2", "Lamp2", "24"]]


def test_the_answers_go_by_page_and_then_by_the_name_of_the_profile():
    base = {"launch_id": "a" * 32, "launched": 1, "status": "success"}
    jobs = [{**base, "profile": name, "launch_item": f"u{place}", "launch_place": place, "created": number} for number, (name, place) in enumerate([("Shop 10", 1), ("Shop 2", 1), ("7", 0), ("Shop 2", 0), ("shop 1", 0), ("Shop 10", 0)])]
    assert [(job["launch_place"], job["profile"]) for job in launch_results.newest(jobs)] == [(0, "7"), (0, "shop 1"), (0, "Shop 2"), (0, "Shop 10"), (1, "Shop 2"), (1, "Shop 10")]
