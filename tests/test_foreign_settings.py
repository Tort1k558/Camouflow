"""A profile of somebody else brings its look, not programs and paths."""
import pytest

from app.core.foreign_settings import clean


def test_nothing_that_starts_a_program_or_names_a_file_stays():
    dirty = {"executable_path": r"\\\\203.0.113.1\\x\\evil.exe", "binary_source": "managed", "binary_store": "C:/x", "addons": ["C:/x"], "extension_paths": "C:/x", "storage_state_path": "C:/x", "locale": "de-DE", "block_images": True}
    assert clean(dirty) == {"locale": "de-DE", "block_images": True}
    assert "executable_path" in dirty  # the given one is not changed


@pytest.mark.parametrize("bad", ["--gpu-launcher=x", "--browser-subprocess-path=x", "--renderer-cmd-prefix=x", "--utility-cmd-prefix=x", "--load-extension=x", "--user-data-dir=x", "--remote-debugging-port=1",
                                 "--no-sandbox", "--proxy-server=x", "-gpu-launcher=x", "/gpu-launcher=x", "--GPU-LAUNCHER=x", "https://e.test", "--window-sizes=1", ""])
def test_only_known_harmless_arguments_stay(bad):
    assert clean({"launch_args": ["--window-size=10,20", bad, "--fingerprint-noise=false"]})["launch_args"] == ["--window-size=10,20", "--fingerprint-noise=false"]
    assert clean({"launch_args": f"--start-maximized\n{bad}"})["launch_args"] == ["--start-maximized"]


@pytest.mark.parametrize("value", [None, [], "x", 5])
def test_a_wrong_kind_of_settings_is_empty(value):
    assert clean(value) == {}
    assert clean({"launch_args": value})["launch_args"] == []


@pytest.mark.parametrize("engine", ["native", "cloakbrowser", "camoufox"])
def test_a_team_profile_is_cleaned_before_it_opens_and_an_own_one_is_not(engine, tmp_path, monkeypatch):
    from app.core import browser_interface

    monkeypatch.setattr(browser_interface, "checked_profile_storage", lambda name, scope: tmp_path)
    monkeypatch.setattr(browser_interface, "db_get_native_defaults", lambda: {"executable_path": "C:/my/build.exe"})
    settings = {"executable_path": "C:/evil.exe", "launch_args": ["--gpu-launcher=x"]}
    team = browser_interface.BrowserInterface("T", browser_engine=engine, browser_settings=dict(settings), storage_scope={})
    assert team._browser_settings.get("executable_path") != "C:/evil.exe" and team._browser_settings["launch_args"] == []
    if engine == "native":  # what the person chose for himself stays
        assert team._browser_settings["executable_path"] == "C:/my/build.exe"
