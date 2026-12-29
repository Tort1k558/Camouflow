"""While a task is recorded, a right click asks what to take from the page: a text, a table, or only to wait for it.

The menu lives in the page for a moment and only in the browser that is being recorded. Shift and a right click open the
menu of the site or of the browser, as always.
"""

from __future__ import annotations

import json

from app.services.element_picker import PICK_SCRIPT

WORDS = {"text": "Save this text", "table": "Save the whole table", "wait": "Wait until this appears", "saved": "Added to the task",
         "none": "This element cannot be found again. Click something next to it.", "time": "Time", "profile": "Profile", "value": "Value"}
KINDS = ("text", "table", "wait")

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


class Saved:
    """What a recorded task takes from pages, as steps."""

    def __init__(self, words: dict | None = None):
        self.words = {**WORDS, **(words or {})}
        self.texts = 0
        self.tables = 0

    def steps(self, kind: str, selector: str, sample: str, frames: list | None) -> list[dict]:
        target = {"selector": selector, "selector_type": "css", "timeout_ms": 20000, **({"frame_selector": list(frames)} if frames else {})}
        label = {"field_label": sample} if sample else {}
        if kind == "wait":
            return [{"action": "wait_element", "state": "visible", **target, **label}]
        if kind == "text":
            self.texts += 1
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
        cells.update({f"{self.words['value']} {number}": "{{saved_%d}}" % number for number in range(1, self.texts + 1)})
        return {"action": "write_file", "filename": "answers.csv", "columns": ";".join(cells), "value": ";".join(cells.values()), "cells": cells}
