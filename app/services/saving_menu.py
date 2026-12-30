"""While a task is recorded, a right click asks what to take from the page: a text, a table, or only to wait for it.

The menu lives in the page for a moment and only in the browser that is being recorded. Shift and a right click open the
menu of the site or of the browser, as always.
"""

from __future__ import annotations

import json
import re

from app.services.element_picker import PICK_SCRIPT

WORDS = {"text": "Save this text", "table": "Save the whole table", "wait": "Wait until this appears", "saved": "Added to the task",
         "none": "This element cannot be found again. Click something next to it.", "time": "Time", "profile": "Profile", "value": "Value", "price": "Price"}
KINDS = ("text", "table", "wait")
_MONEY = re.compile(r"[€$£¥₽₴₸₺]\s?\d|\d\s?[€$£¥₽₴₸₺]|\d\s?(?:eur|usd|gbp|pln|rub|uah|kzt|zł|zl|руб|грн|тг)\b", re.I)

_FIND = PICK_SCRIPT[PICK_SCRIPT.index("    const steady = "):PICK_SCRIPT.index("    const at = event")]
_MENU = r"""
    {
        const say = __WORDS__;
""" + _FIND + r"""
        let menu = null;
        const close = () => { menu?.remove(); menu = null; };
        const inside = event => menu !== null && event.composedPath().includes(menu);
        const box = (parent, tag, text, style) => {
            const el = document.createElement(tag);
            el.textContent = text;
            Object.assign(el.style, {all: 'unset', display: 'block', boxSizing: 'border-box', font: '14px/1.35 "Segoe UI", sans-serif', ...style});
            parent.append(el);
            return el;
        };
        const show = (x, y) => {
            close();
            menu = document.createElement('div');
            menu.setAttribute('popover', 'manual');
            Object.assign(menu.style, {position: 'fixed', inset: 'auto', left: x + 'px', top: y + 'px', margin: '0', padding: '6px', width: '260px', border: '0', borderRadius: '10px', background: '#1a231e', color: '#fff', boxShadow: '0 8px 30px rgba(0,0,0,.45)', zIndex: '2147483647', boxSizing: 'border-box'});
            document.documentElement.append(menu);
            try { menu.showPopover(); } catch (_) {}
        };
        const settle = () => {
            const r = menu.getBoundingClientRect();
            if (r.right > innerWidth) menu.style.left = Math.max(4, innerWidth - r.width - 4) + 'px';
            if (r.bottom > innerHeight) menu.style.top = Math.max(4, innerHeight - r.height - 4) + 'px';
        };
        const note = text => { box(menu, 'div', text, {padding: '8px 10px', color: '#d1f564'}); settle(); const shown = menu; setTimeout(() => { if (menu === shown) close(); }, 1200); };
        const listen = (name, act) => window.addEventListener(name, act, {capture: true, signal: controller.signal});
        let choices = [];
        listen('contextmenu', event => {
            if (!event.isTrusted || event.shiftKey || !window.__camouflowRecording) return;
            const el = event.target instanceof Element ? event.target : null;
            event.preventDefault();
            event.stopImmediatePropagation();
            if (!el || inside(event)) return;
            const text = (el.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 60), table = el.closest('table');
            show(event.clientX, event.clientY);
            if (text) box(menu, 'div', text, {padding: '6px 10px 8px', color: '#aab5ad', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'});
            choices = [];
            const offer = (kind, target, sample) => {
                const row = box(menu, 'div', say[kind], {padding: '9px 10px', borderRadius: '6px', cursor: 'pointer'});
                row.setAttribute('data-kind', kind);
                row.addEventListener('mouseenter', () => { row.style.background = '#34423a'; });
                row.addEventListener('mouseleave', () => { row.style.background = 'none'; });
                choices.push({row, kind, target, sample});
            };
            if (text && !el.matches('input,textarea,select')) offer('text', el, text);
            if (table) offer('table', table, '');
            offer('wait', el, text);
            settle();
        });
        for (const name of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'dblclick', 'auxclick']) listen(name, event => { if (inside(event)) event.stopImmediatePropagation(); });
        listen('click', event => {
            if (menu === null || !event.isTrusted || event.button !== 0) return;
            event.preventDefault();  // a click outside only closes the menu, as everywhere
            event.stopImmediatePropagation();
            const path = event.composedPath(), chosen = choices.find(item => path.includes(item.row));
            if (!chosen) { if (!inside(event)) close(); return; }
            choices = [];
            menu.replaceChildren();
            const selector = find(chosen.target);
            if (!selector) { note(say.none); return; }
            send({save: chosen.kind, selector, sample: chosen.sample});
            note(say.saved);
        });
        listen('keydown', event => { if (menu !== null && event.key === 'Escape') { event.preventDefault(); event.stopImmediatePropagation(); close(); } });
        listen('scroll', close);
    }
"""


def with_menu(script: str, words: dict | None = None) -> str:
    """The recording script with the menu in it; it uses `send` and `controller` of that script."""
    place = script.rindex("})();")
    told = json.dumps({**WORDS, **{key: str(value)[:120] for key, value in (words or {}).items() if key in WORDS}})
    return script[:place] + _MENU.replace("__WORDS__", told) + script[place:]


ANSWERS = "answers.csv"


def _written(cells: dict) -> dict:
    return {"columns": ";".join(cells), "value": ";".join(cells.values()), "cells": cells}


def free_name(wanted: str, taken: list) -> str:
    """The same name twice would lose a column; a semicolon or a new line would break the heading."""
    name = " ".join(str(wanted).replace(";", " ").replace("{{", " ").split())[:60]
    if not name:
        return ""
    free, number = name, 2
    while free.casefold() in {str(item).casefold() for item in taken}:
        free, number = f"{name} {number}", number + 1
    return free


def _answers(steps: list) -> dict | None:
    return next((step for step in reversed(steps) if step.get("action") == "write_file" and step.get("filename") == ANSWERS and isinstance(step.get("cells"), dict)), None)


def columns_of(steps: list) -> list[dict]:
    """Names of what was saved, with an example of each, for the page of the recording."""
    step = _answers(steps)
    if step is None:
        return []
    examples = {"{{" + str(item.get("to_var")) + "}}": str(item.get("field_label") or "") for item in steps if item.get("action") == "extract_text"}
    return [{"name": name, "sample": examples[value]} for name, value in step["cells"].items() if value in examples]


def with_names(steps: list, names: list) -> list:
    """The steps with other names of the saved values; an empty name changes nothing."""
    old, step = [row["name"] for row in columns_of(steps)], _answers(steps)
    if step is None or len(names) != len(old):
        return steps
    cells: dict = {}
    for column, value in step["cells"].items():
        wanted = str(names[old.index(column)]) if column in old else column
        cells[free_name(wanted, list(cells)) or free_name(column, list(cells))] = value
    return [{**item, **_written(cells)} if item is step else item for item in steps]


class Saved:
    """What a recorded task takes from pages, as steps."""

    def __init__(self, words: dict | None = None):
        self.words = {**WORDS, **(words or {})}
        self.texts = 0
        self.tables = 0
        self.names: list[str] = []  # columns, in the order of saving

    def steps(self, kind: str, selector: str, sample: str, frames: list | None) -> list[dict]:
        target = {"selector": selector, "selector_type": "css", "timeout_ms": 20000, **({"frame_selector": list(frames)} if frames else {})}
        label = {"field_label": sample} if sample else {}
        if kind == "wait":
            return [{"action": "wait_element", "state": "visible", **target, **label}]
        if kind == "text":
            self.texts += 1
            self.names.append(free_name(self.words["price"] if _MONEY.search(sample) else f"{self.words['value']} {self.texts}", [self.words["time"], self.words["profile"], *self.names]))
            return [{"action": "extract_text", "to_var": f"saved_{self.texts}", **target, **label}]
        self.tables += 1
        name = f"table_{self.tables}"
        return [{"action": "extract_text", "format": "table", "to_var": name, **target},
                {"action": "write_file", "filename": "tables.csv" if self.tables == 1 else f"tables-{self.tables}.csv", "value": "{{" + name + "}}"}]

    def last_step(self) -> dict | None:
        """All saved texts of a run are one row, so that the answers of many profiles stand under each other."""
        if not self.texts:
            return None
        cells = {self.words["time"]: "{{timestamp}}", self.words["profile"]: "{{name}}"}
        cells.update({name: "{{saved_%d}}" % number for number, name in enumerate(self.names, 1)})
        return {"action": "write_file", "filename": ANSWERS, **_written(cells)}
