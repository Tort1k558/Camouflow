"""Result files of remote runs: only what the run wrote, only with consent, never at the cost of the status."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from app.services.server_client import ServerClientError
from app.services.steps import data
from app.ui.bridge import remote as module
from test_remote_runs import kit  # noqa: F401


def writer(outputs, artifacts):
    mixin = next(item for item in vars(data).values() if isinstance(item, type) and hasattr(item, "_action_write_file"))
    self = type("Run", (mixin,), {})()
    self._output_directory, self._run_artifact_dir, self.logger = outputs, artifacts, logging.getLogger("test")
    self._apply_template = lambda value: value
    return lambda name, text: asyncio.run(self._action_write_file({"filename": name, "value": text}))


def test_a_run_keeps_only_its_own_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "OUTPUTS_DIR", tmp_path)
    write = writer(tmp_path, tmp_path / "runs/one")
    (tmp_path / "prices.txt").write_text("older run\n", encoding="utf-8")
    write("prices.txt", "5 €")
    write("prices.txt", "6 €")
    write("sub/a.json", "[]")
    write("../outside.txt", "no")
    writer(tmp_path, None)("prices.txt", "without a folder")
    assert module.result_files(str(tmp_path / "runs/one")) == ([{"name": "prices.txt", "content": "5 €\n6 €\n"}, {"name": "sub/a.json", "content": "[]\n"}], "")
    assert (tmp_path / "prices.txt").read_text(encoding="utf-8") == "older run\n5 €\n6 €\nwithout a folder\n"
    assert module.result_files("") == ([], "")


def test_large_results_stay_on_the_computer_and_it_is_said(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "results/big.txt").write_bytes(b"x" * (module.MAX_RESULT + 1))
    (tmp_path / "results/small.txt").write_bytes(b"ok")
    files, note = module.result_files(str(tmp_path))
    assert [item["name"] for item in files] == ["small.txt"] and "big.txt" in note


@pytest.fixture
def finished(kit, tmp_path):  # noqa: F811
    (tmp_path / "results").mkdir()
    (tmp_path / "results/a.txt").write_text("found", encoding="utf-8")
    bridge = kit.bridge()
    bridge.setEnabled(True)
    kit.server.jobs = [kit.server.job]
    bridge.poll()

    def finish():
        kit.queue.jobs[0].update(status="success", artifacts=str(tmp_path))
        kit.operations.changed.emit()
        kit.server.calls.clear()
        bridge.poll()
        return [body for path, body in kit.server.calls if path.endswith("/report")]
    return SimpleNamespace(bridge=bridge, finish=finish, kit=kit)


def test_files_leave_the_computer_only_after_consent(finished):
    assert not finished.bridge.sendsFiles
    (report,) = finished.finish()
    assert "files" not in report and report["status"] == "success"


def test_allowed_files_go_with_the_status(finished):
    finished.bridge.setSendsFiles(True)
    (report,) = finished.finish()
    assert report["files"] == [{"name": "a.txt", "content": "found"}] and report["error"] == ""


def test_turning_remote_runs_off_stops_files_too(finished):
    finished.bridge.setSendsFiles(True)
    finished.bridge.setEnabled(False)
    assert not finished.bridge.sendsFiles
    (report,) = finished.finish()
    assert "files" not in report


def test_a_server_that_refuses_files_still_gets_the_status(finished, monkeypatch):
    finished.bridge.setSendsFiles(True)
    request = module.ServerClient.request

    def refuse(self, method, path, payload):
        if "files" in payload:
            raise ServerClientError("422 Unprocessable")
        return request(self, method, path, payload)
    monkeypatch.setattr(module.ServerClient, "request", refuse)
    (report,) = finished.finish()
    assert report["status"] == "success" and "did not accept" in report["error"]
