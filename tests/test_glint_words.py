"""Refusals of Glint are told in plain words, in Russian as well."""
import ast
import json
from pathlib import Path

from app.ui.explain_error import _GLINT, explain

ROOT = Path(__file__).resolve().parents[1]


def test_every_refusal_still_exists_and_is_translated():
    said = "".join((ROOT / "app/core/native" / name).read_text(encoding="utf-8") for name in ("configuration.py", "distribution.py"))
    words = json.loads((ROOT / "app/qml/i18n/ru.json").read_text(encoding="utf-8"))
    texts = {node.value for node in ast.walk(ast.parse(said.replace("from __future__ import annotations", ""))) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    assert not [key for key in _GLINT if key not in texts]
    assert not [value for value in _GLINT.values() if value not in words or "Native" in value]


def test_inside_a_longer_message():
    assert explain("Could not open Shop: Native timezone must be a valid IANA timezone").startswith("Could not open Shop: There is no such time zone")
    assert explain("Native release metadata is missing or unsafe") == "Glint release metadata is missing or unsafe"
    assert explain("NativeRuntime is a name") == "NativeRuntime is a name"
