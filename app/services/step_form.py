"""What each scenario action needs, in words a person understands, for the step editor.

A field lists the keys an executor accepts for one value: the first one present is shown, and all
keys in ``write`` receive the edited value. Everything the form does not describe stays in the
step untouched and is available as JSON.
"""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Tuple

Choice = Tuple[str, str]
COMMON_KEYS = ("action", "tag", "next_success_step", "next_error_step", "_pos")
_LOAD: List[Choice] = [("load", "Page and images loaded"), ("domcontentloaded", "Page text ready"),
                       ("networkidle", "No network activity"), ("commit", "Server answered")]
_FIND: List[Choice] = [("css", "CSS"), ("xpath", "XPath"), ("text", "Visible text"), ("id", "ID"), ("name", "Name"), ("test_id", "Test ID")]
_OPERATORS: List[Choice] = [("equals", "is equal to"), ("not_equals", "is not equal to"), ("contains", "contains"),
                            ("not_contains", "does not contain"), ("startswith", "starts with"), ("endswith", "ends with"),
                            ("is_empty", "is empty"), ("not_empty", "is not empty"), ("gt", "is greater than"), ("gte", "is at least"),
                            ("lt", "is less than"), ("lte", "is at most"), ("regex", "matches a pattern")]


def _field(keys, label, kind="text", hint="", choices=None, default="", write=None, only=None) -> Dict[str, Any]:
    keys = (keys,) if isinstance(keys, str) else tuple(keys)
    return {"key": keys[0], "keys": keys, "write": tuple(write or keys[:1]), "label": label, "kind": kind, "hint": hint,
            "choices": choices or [], "default": default, "only": only}


_SELECTOR = [_field(("selector_type", "selector_kind"), "Find by", "choice", choices=_FIND, default="css"),
             _field("selector", "Element", hint="For example: button.next")]
_TIMEOUT = _field("timeout_ms", "Wait up to, seconds", "milliseconds", hint="Default")
_ADDRESS = _field(("url", "value"), "Address", hint="https://example.com", write=("url", "value"))
_PATTERN = _field(("pattern", "targets_string"), "Pattern", hint="{{login}}:{{password}}", write=("pattern", "targets_string"))
_TAB = _field(("tab_index", "index"), "Tab number, from 0", "integer")

FIELDS: Dict[str, List[Dict[str, Any]]] = {
    "start": [], "end": [], "python": [],
    "goto": [_ADDRESS, _field("wait_until", "Continue when", "choice", choices=_LOAD, default="load"), _TIMEOUT],
    "new_tab": [_field(("value", "url"), "Address", hint="Empty = blank tab", write=("value", "url")),
                _field("wait_until", "Continue when", "choice", choices=_LOAD, default="load"), _TIMEOUT],
    "wait_for_load_state": [_field(("state", "wait_until"), "Wait for", "choice", choices=_LOAD[:3], default="load"), _TIMEOUT],
    "wait_element": [*_SELECTOR, _field("state", "Until it is", "choice", default="visible",
                                        choices=[("visible", "Visible"), ("hidden", "Hidden"), ("attached", "On the page"), ("detached", "Gone")]), _TIMEOUT],
    "sleep": [_field("seconds", "Seconds", "number", default="0")],
    "click": [*_SELECTOR, _field("button", "Mouse button", "choice", choices=[("left", "Left"), ("right", "Right"), ("middle", "Middle")], default="left"), _TIMEOUT],
    "type": [*_SELECTOR, _field(("value", "text"), "Text", "multiline", hint="Text or {{variable}}", write=("value", "text")),
             _field("clear", "Clear the field first", "boolean", default=True), _TIMEOUT],
    "select_option": [*_SELECTOR, _field("value", "Option value"), _TIMEOUT],
    "set_checked": [*_SELECTOR, _field("value", "Checkbox", "choice", choices=[("true", "Checked"), ("false", "Unchecked")], default="true"), _TIMEOUT],
    "press": [*_SELECTOR, _field("value", "Key", hint="Enter, Tab, Control+A"), _TIMEOUT],
    "answer_dialog": [_field("answer", "Answer (put this step before the click)", "choice", choices=[("accept", "OK"), ("dismiss", "Cancel")], default="accept"),
                      _field("scope", "Answer to", "choice", choices=[("next", "The next question only"), ("all", "All questions until the end")], default="next"),
                      _field("reply", "Text, if the site asks for it", hint="Text or {{variable}}"), _field("to_var", "Save the question to variable")],
    "set_var": [_field(("name", "variable", "var"), "Variable name"), _field(("value", "text"), "Value", "multiline"),
                _field("scope", "Available to", "choice", choices=[("profile", "This profile"), ("shared", "All profiles"), ("both", "This and all profiles")], default="profile")],
    "parse_var": [_field(("from_var", "var", "name"), "Variable to split"), _PATTERN],
    "pop_shared": [_field("value", "Shared list", hint="Name of a shared variable"), _PATTERN],
    "extract_text": [*_SELECTOR, _field(("to_var", "var", "name"), "Save to variable"),
                     _field("format", "Take", "choice", choices=[("", "Text"), ("visible", "Visible text with line breaks"), ("table", "Table as JSON")]),
                     _field("attribute", "Attribute instead of text", hint="For example: href"), _TIMEOUT],
    "write_file": [_field(("filename", "file"), "File in outputs", hint="results.txt"), _field(("value", "text", "message"), "Line to add", "multiline"), _field(("columns",), "Names of columns, for a table", hint="Time;Price")],
    "http_request": [_field(("value", "url"), "Address", hint="https://api.example.com"),
                     _field(("method", "http_method"), "Method", "choice", choices=[(m, m) for m in ("GET", "POST", "PUT", "PATCH", "DELETE")], default="GET"),
                     _field(("response_var", "to_var"), "Save the answer to variable")],
    "compare": [_field(("left_var", "from_var", "var", "name"), "Variable"),
                _field(("op", "operator"), "Condition", "choice", choices=_OPERATORS, default="equals"),
                _field(("value", "right", "b"), "Value", only=("op", ("is_empty", "not_empty")))],
    "switch_tab": [_TAB], "close_tab": [_TAB],
    "set_tag": [_field(("value", "stage"), "Profile tag")],
    "run_scenario": [_field(("scenario", "scenario_name", "name", "value"), "Scenario", "scenario")],
    "log": [_field(("message", "text", "value"), "Message", "multiline", write=("message", "value"))],
}
_OPERATOR_ALIASES = {"eq": "equals", "==": "equals", "ne": "not_equals", "!=": "not_equals", ">": "gt", ">=": "gte", "<": "lt", "<=": "lte",
                     "empty": "is_empty", "has_value": "not_empty", "re": "regex", "match": "regex"}


def _shown(field: Dict[str, Any], step: Dict[str, Any]) -> Any:
    value = next((step[key] for key in field["keys"] if step.get(key) not in (None, "")), field["default"])
    kind = field["kind"]
    if kind == "boolean":
        return bool(value)
    if kind == "milliseconds":
        try:
            return f"{float(value) / 1000:g}" if float(value) > 0 else ""
        except (TypeError, ValueError):
            return str(value)
    if kind == "choice":
        value = str(value).lower() if field["key"] != "method" else str(value).upper()
        return _OPERATOR_ALIASES.get(value, value) if field["key"] == "op" else value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return "" if value is None else f"{value:g}" if isinstance(value, float) else str(value)


def describe(step: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Rows for the editor. An unknown stored choice is offered as is, never replaced silently."""
    rows = []
    for field in FIELDS.get(str(step.get("action") or ""), []):
        value = _shown(field, step)
        choices = [{"value": key, "label": label} for key, label in field["choices"]]
        if field["kind"] == "choice" and value not in {choice["value"] for choice in choices}:
            choices.append({"value": value, "label": str(value)})
        rows.append({"key": field["key"], "label": field["label"], "kind": field["kind"], "hint": field["hint"], "value": value, "choices": choices,
                     "hiddenBy": field["only"][0] if field["only"] else "", "hiddenValues": list(field["only"][1]) if field["only"] else []})
    return rows


def extra(step: Dict[str, Any]) -> Dict[str, Any]:
    """Settings of the step that the form does not show."""
    known = set(COMMON_KEYS)
    for field in FIELDS.get(str(step.get("action") or ""), []):
        known.update(field["keys"])
    return {key: value for key, value in step.items() if key not in known}


def _parsed(field: Dict[str, Any], value: Any) -> Any:
    """The stored value, or None to leave the key out."""
    kind = field["kind"]
    if kind == "boolean":
        return bool(value)
    text = str(value if value is not None else "")
    text = text if kind == "multiline" else text.strip()
    if text == "":
        return None
    if kind in ("number", "milliseconds", "integer"):
        try:
            number = float(text.replace(",", "."))
        except ValueError:
            raise ValueError(f"{field['label']}: enter a number") from None
        if not math.isfinite(number) or number < 0 or (kind == "integer" and number != int(number)):
            raise ValueError(f"{field['label']}: enter a {'whole ' if kind == 'integer' else ''}number, 0 or more")
        if kind == "milliseconds":
            return round(number * 1000) or None
        return int(number) if number == int(number) and kind == "integer" else number
    return text


def apply(step: Dict[str, Any], values: Dict[str, Any], extra_values: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A new step with the edited values; the given step is not modified."""
    fields = FIELDS.get(str(step.get("action") or ""))
    result = {key: value for key, value in step.items() if key in COMMON_KEYS} if fields is not None else dict(step)
    result.update(extra(step) if extra_values is None else extra_values)
    for field in fields or []:
        if field["key"] not in values:
            result.update({key: step[key] for key in field["keys"] if key in step})
            continue
        if values[field["key"]] == _shown(field, step):  # untouched: keep the exact original spelling and keys
            result.update({key: step[key] for key in field["keys"] if key in step})
            continue
        value = _parsed(field, values[field["key"]])
        if value is not None:
            result.update(dict.fromkeys(field["write"], value))
    return result
