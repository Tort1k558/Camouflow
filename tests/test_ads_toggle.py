"""The ad blocker of Camoufox is switched on the Browsers page without touching other excluded add-ons."""
import re
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[1] / "app/qml/pages/BrowserPage.qml"


def test_the_name_is_known_to_camoufox():
    from camoufox import DefaultAddons

    from app.core.browser_launchers import CamoufoxLaunchBuilder
    assert CamoufoxLaunchBuilder._normalize_exclude_addons(["UBO"]) == [DefaultAddons.UBO]


@pytest.mark.parametrize("before, blocked, off, on", [("", True, "UBO", ""), ("other", True, "other\nUBO", "other"), ("UBO", False, "UBO", ""), ("DefaultAddons.ubo\nother", False, "other\nUBO", "other")])
def test_switching(before, blocked, off, on):
    from PyQt6.QtQml import QJSEngine
    from PyQt6.QtWidgets import QApplication
    application = QApplication.instance() or QApplication([])
    text = PAGE.read_text(encoding="utf-8")
    functions = "\n".join(re.findall(r"^    (function (?:excludedAddons|isAdBlocker)\(.*)$", text, re.M))
    line = next(line for line in text.splitlines() if "Block ads (uBlock Origin)" in line)
    checked = re.search(r"checked: (.*?); onToggled", line)[1]
    toggle = re.search(r"onToggled: (function\(value\) \{.*\}) \}", line)[1]
    engine = QJSEngine()
    assert application is not None
    script = "var saved; var browserSettingsBridge = {excludeAddonsText: %r}; ['setListText', 'setValue'].forEach(n => browserSettingsBridge[n] = (k, v) => { saved = [k, v] });\n%s\nvar root = {excludedAddons: excludedAddons, isAdBlocker: isAdBlocker};" % (before, functions)
    engine.evaluate(script)
    assert engine.evaluate(checked).toBool() is blocked
    for value, expected in (("false", off), ("true", on)):
        result = engine.evaluate(f"({toggle})({value}); saved")
        assert not result.isError() and [result.property(0).toString(), result.property(1).toString()] == ["exclude_addons", expected]
