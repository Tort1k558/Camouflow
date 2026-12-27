"""A repeating task tells when its answer has changed, and its old recordings are removed."""
import time

import pytest

from app.services import repeats
from app.storage import db

ID = "a" * 32


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "OUTPUTS_DIR", tmp_path / "outputs")
    count = iter(range(1000))

    def go(text=None, profile="Shop", name="p.csv", status="success"):
        root = tmp_path / f"outputs/runs/{next(count)}"
        (root / "results").mkdir(parents=True)
        (root / "trace.zip").write_bytes(b"x")
        if text is not None:
            (root / "results" / name).write_text(text, encoding="utf-8")
        job = {"repeat_id": ID, "status": status, "profile": profile, "artifacts": str(root), "finished": time.time()}
        return repeats.keep(job), job, root
    return go


def test_only_a_new_answer_is_news(run):
    assert run("2026-12-27-01-00;34;https://a.test\n")[0] == ""  # the first one is shown on the page
    assert run("2026-12-27-02-00;34;https://a.test\n")[0] == ""  # only the time differs
    assert run("2026-12-27-03-00;29;https://a.test\n")[0] == "29 · https://a.test"
    assert run("2026-12-27-03-00;29;https://a.test\n", profile="Other")[0] == ""


def test_a_price_that_is_low_again_is_news(run):
    assert [run(text)[0] for text in (None, "34\n", None, "34\n", "34\n")] == ["", "34", "", "34", ""]


def test_a_failed_run_says_nothing_and_forgets_nothing(run):
    run("34\n")
    assert run("99\n", status="failed")[0] == "" and run("34\n")[0] == ""


def test_old_recordings_go_but_other_files_of_the_person_stay(run, tmp_path):
    _, table, first = run("34\n")
    _, page, second = run("text", name="page.txt")
    assert repeats.discard(table) and not first.exists()
    assert not repeats.discard(page) and second.exists()
    failed = run("1\n", status="failed")
    assert not repeats.discard(failed[1]) and failed[2].exists()
    assert not repeats.discard({**table, "artifacts": str(tmp_path)}) and not repeats.discard({**table, "artifacts": str(tmp_path / "outputs/runs")}) and tmp_path.exists()
