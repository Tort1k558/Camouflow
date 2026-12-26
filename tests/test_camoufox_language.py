"""The language of Camoufox: once for a profile, again after a move or an update, and never in the way of a start."""
import asyncio
import io
import json
import zipfile

import pytest

from app.core import camoufox_language as subject


@pytest.mark.parametrize("locale, code", [("ru-RU", "ru"), ("de-AT", "de"), ("pt-PT", "pt-PT"), ("pt-AO", "pt-BR"), ("es-ES", "es-ES"), ("es-CO", "es-MX"), ("en-US", ""), ("en", ""), ("en-GB", "en-GB"), ("en-AU", "en-GB"),
                                          ("zh-TW", "zh-TW"), ("zh-SG", "zh-CN"), ("sv-SE", "sv-SE"), ("nb-NO", "nb-NO"), ("xx-YY", ""), ("", ""), ("pl_PL", "pl")])
def test_the_name_of_a_pack(locale, code):
    assert subject.pack_code(locale) == code


def pack(code):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"browser_specific_settings": {"gecko": {"id": f"langpack-{code}@firefox.mozilla.org"}}}))
    return data.getvalue()


@pytest.fixture
def desk(tmp_path, monkeypatch):
    subject._failed.clear()
    asked, starts, answer = [], [], {"data": pack("de")}

    def open_address(address, timeout):
        asked.append(address)
        if answer["data"] is None:
            raise OSError("no connection")
        return io.BytesIO(answer["data"])
    monkeypatch.setattr(subject, "DATA_ROOT", tmp_path / "data")
    monkeypatch.setattr(subject.urllib.request, "urlopen", open_address)
    (tmp_path / "browser").mkdir()
    (tmp_path / "browser/application.ini").write_text("[App]\nVersion=152.0.4-beta.30\n", encoding="utf-8")

    async def hidden_start(preferences):
        starts.append(preferences)
        if answer.get("fails"):
            raise RuntimeError("closed")

    def run(name="p", locale="de-DE"):
        (tmp_path / name).mkdir(exist_ok=True)
        return asyncio.run(subject.prepare(tmp_path / name, str(tmp_path / "browser/camoufox.exe"), locale, hidden_start))
    run.asked, run.starts, run.answer, run.folder = asked, starts, answer, tmp_path
    return run


def test_once_for_a_profile(desk):
    assert desk() == desk() == {"intl.locale.requested": "de", "extensions.autoDisableScopes": 0}
    assert len(desk.starts) == 1 and desk.asked == ["https://releases.mozilla.org/pub/firefox/releases/152.0.4/win64/xpi/de.xpi"]
    assert desk("other") and len(desk.starts) == 2 and len(desk.asked) == 1  # the pack itself is kept


def test_again_after_a_move_and_an_update(desk):
    desk()
    (desk.folder / "p").rename(desk.folder / "moved")
    assert desk("moved") and len(desk.starts) == 2
    (desk.folder / "browser/application.ini").write_text("Version=153.0\n", encoding="utf-8")
    assert desk("moved") and len(desk.starts) == 3


@pytest.mark.parametrize("change", [{"data": None}, {"data": b"not a pack"}, {"data": pack("ru")}, {"fails": True}])
def test_a_failure_leaves_english_and_is_tried_again(desk, change):
    desk.answer.update(change)
    assert desk() == {} and not (desk.folder / "p" / subject.MARK).exists()
    assert desk() == {} and len(desk.asked) == 1  # the next start does not wait for the same failure
    subject._failed.clear()  # half an hour later
    desk.answer.update({"data": pack("de"), "fails": False})
    assert desk()["intl.locale.requested"] == "de"


def test_american_english_needs_nothing(desk):
    assert desk(locale="en-US") == {} and not desk.asked and not desk.starts
