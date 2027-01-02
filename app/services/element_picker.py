"""A person points at an element of a page instead of writing a CSS selector."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

from .page_names import new_start, under

START = new_start()  # for places shown by a person; a recording has names of its own
PICK_SCRIPT = r"""(words) => new Promise(done => {
    if (window.__camouflowPick) window.__camouflowPick(null);
    const top = tag => {
        const el = document.createElement(tag);
        el.setAttribute('popover', 'manual');
        Object.assign(el.style, {position: 'fixed', inset: 'auto', margin: '0', padding: '0', border: '0', overflow: 'visible', pointerEvents: 'none', zIndex: '2147483647', boxSizing: 'border-box'});
        document.documentElement.append(el);
        try { el.showPopover(); } catch (_) {}
        return el;
    };
    const shield = top('div'), box = top('div'), note = top('div');  // without the shield a click in a frame goes into it
    Object.assign(shield.style, {left: '0', top: '0', width: '100vw', height: '100vh', maxWidth: 'none', maxHeight: 'none', background: 'transparent', pointerEvents: 'auto', cursor: 'crosshair'});
    const cover = on => { shield.style.pointerEvents = on ? 'auto' : 'none'; };
    Object.assign(box.style, {background: 'rgba(209,245,100,.28)', outline: '3px solid #7c9c1f', borderRadius: '3px', display: 'none'});
    Object.assign(note.style, {top: '14px', left: '50%', transform: 'translateX(-50%)', maxWidth: '90vw', padding: '12px 18px', background: '#1a231e', color: '#fff', font: '15px/1.4 "Segoe UI", sans-serif', borderRadius: '10px', boxShadow: '0 6px 24px rgba(0,0,0,.35)'});
    note.textContent = words.hint;
    const steady = value => value && value.length < 80 && !/\d{3,}|[{}]|^\d/.test(value);
    const only = css => { try { return document.querySelectorAll(css).length === 1; } catch (_) { return false; } };
    const names = el => {
        const tag = el.tagName.toLowerCase(), found = [];
        if (steady(el.id)) found.push('#' + CSS.escape(el.id));
        for (const attr of ['data-testid', 'data-test', 'data-qa', 'itemprop', 'name', 'aria-label', 'placeholder']) {
            const value = el.getAttribute(attr);
            if (steady(value)) found.push(tag + '[' + attr + '=' + JSON.stringify(value) + ']');
        }
        const classes = [...el.classList].filter(steady).slice(0, 6);
        for (const name of classes) found.push('.' + CSS.escape(name));
        if (classes.length > 1) found.push('.' + classes.map(name => CSS.escape(name)).join('.'));
        return found;
    };
    const find = target => {
        const chain = [];
        for (let el = target; el && el !== document.documentElement; el = el.parentElement) {
            for (const name of names(el)) {
                const css = [name, ...chain].join(' > ');
                if (only(css)) return css;
            }
            const tag = el.tagName.toLowerCase(), same = el.parentElement ? [...el.parentElement.children].filter(item => item.tagName === el.tagName) : [el];
            chain.unshift(same.length > 1 ? tag + ':nth-of-type(' + (same.indexOf(el) + 1) + ')' : tag);
            if (only(chain.join(' > '))) return chain.join(' > ');
        }
        return '';
    };
    const at = event => {
        const el = document.elementsFromPoint(event.clientX, event.clientY).find(item => item !== shield && item !== box && item !== note);
        return el && el !== document.documentElement && el !== document.body ? el : null;
    };
    const control = new AbortController(), listen = (name, act) => window.addEventListener(name, act, {capture: true, signal: control.signal});
    const finish = result => { control.abort(); for (const el of [shield, box, note]) el.remove(); if (window.__camouflowPick === finish) delete window.__camouflowPick; done(result); };
    window.__camouflowPick = finish;
    listen('pointermove', event => {
        cover(!event.ctrlKey);
        const el = event.ctrlKey ? null : at(event);
        box.style.display = el ? 'block' : 'none';
        if (el) { const r = el.getBoundingClientRect(); Object.assign(box.style, {left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px'}); }
    });
    const hold = event => { if (event.isTrusted && !event.ctrlKey) { event.preventDefault(); event.stopImmediatePropagation(); } };
    for (const name of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'auxclick', 'dblclick', 'contextmenu']) listen(name, hold);
    listen('click', event => {
        if (!event.isTrusted || event.ctrlKey) return;
        hold(event);
        const el = at(event);
        if (!el) return;
        if (el.tagName === 'IFRAME' || el.tagName === 'FRAME') { note.textContent = words.frame; return; }
        const selector = find(el);
        if (!selector) { note.textContent = words.none; return; }
        finish({selector, text: (el.innerText || el.value || el.getAttribute('alt') || '').trim().replace(/\s+/g, ' ').slice(0, 120)});
    });
    listen('wheel', event => {
        if (event.ctrlKey || event.target !== shield) return;
        for (let el = at(event); el; el = el.parentElement) {
            const before = el.scrollTop;
            el.scrollTop += event.deltaY;
            if (el.scrollTop !== before) { box.style.display = 'none'; return; }
        }
    });
    listen('keyup', event => { if (event.key === 'Control') cover(true); });
    listen('keydown', event => { if (event.key === 'Control') cover(false); if (event.key === 'Escape') { event.preventDefault(); event.stopImmediatePropagation(); finish(null); } });
})"""


async def pick(page: Any, words: Dict[str, str]) -> Optional[Dict[str, str]]:
    """What the person has clicked, or None after Escape. With Ctrl the page works as usual, also to go to another one."""
    while not page.is_closed():
        try:
            return await page.evaluate(under(START, PICK_SCRIPT), words)
        except Exception:  # the page was replaced: ask on the next one
            if page.is_closed():
                break
            await asyncio.sleep(0.3)
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=30000)
            except Exception:
                pass
    raise RuntimeError("The page was closed before anything was chosen")
