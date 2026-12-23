"""Bounded DOM extraction shared by AI tasks and deterministic scenarios."""

from __future__ import annotations

import csv
import io
import json

TABLE_SCRIPT = """table => {
    if (table.tagName !== 'TABLE') throw new Error('Select a HTML table');
    const rows = [...table.rows];
    if (rows.length > 201) throw new Error('Table exceeds 200 data rows');
    if (rows.some(row => [...row.cells].some(cell => cell.colSpan !== 1 || cell.rowSpan !== 1)))
        throw new Error('Merged table cells are not supported');
    const clean = cell => {
        const copy = cell.cloneNode(true);
        copy.querySelectorAll('input,textarea,[contenteditable],script,style').forEach(el => el.remove());
        return (copy.textContent || '').replace(/\\s+/g, ' ').trim();
    };
    const cells = rows.map(row => [...row.cells].map(clean));
    if (JSON.stringify(cells).length > 1024 * 1024) throw new Error('Table exceeds 1 MiB');
    return cells;
}"""


async def extract_table(locator) -> list[dict[str, str]]:
    cells = await locator.evaluate(TABLE_SCRIPT)
    if len(cells) < 2:
        raise ValueError("Table needs a header and at least one data row")
    headers = cells[0]
    if not 1 <= len(headers) <= 30:
        raise ValueError("Table must have 1-30 columns")
    if any(not name for name in headers) or len(set(headers)) != len(headers):
        raise ValueError("Table headers must be non-empty and unique")
    if any(len(row) != len(headers) for row in cells[1:]):
        raise ValueError("Merged or inconsistent table cells are not supported")
    result = [dict(zip(headers, row)) for row in cells[1:]]
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > 1024 * 1024:
        raise ValueError("Extracted table exceeds 1 MiB")
    return result


def table_csv(rows: list[dict]) -> str:
    if not rows:
        raise ValueError("No table rows to export")
    output = io.StringIO(newline="")
    headers = list(rows[0])
    writer = csv.writer(output)

    def safe_cell(value):
        text = str(value)
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text

    writer.writerow([safe_cell(header) for header in headers])
    for row in rows:
        if set(row) != set(headers):
            raise ValueError("CSV rows must have consistent columns")
        writer.writerow([safe_cell(row[header]) for header in headers])
    return output.getvalue()


# Finds the smallest visible element with the given text and describes it without using the text
# itself: the next run is expected to find a different price or status in the same place.
LOCATE_TEXT_JS = r"""wanted => {
    const plain = value => String(value || '').replace(/\s+/g, '');
    const target = plain(wanted);
    const skipped = 'input,textarea,select,[contenteditable],script,style,noscript,template';
    const visible = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden'; };
    const holds = el => !el.closest(skipped) && plain(el.textContent).includes(target) && visible(el);
    const found = [...document.body.querySelectorAll('*')].filter(el => holds(el) && ![...el.children].some(holds));
    const el = found.find(item => plain(item.textContent) === target) || found[0];
    if (!el) return null;
    const tag = el.tagName.toLowerCase();
    const matches = selector => { try { return [...document.querySelectorAll(selector)]; } catch (_) { return []; } };
    for (const name of ['data-testid', 'id', 'itemprop', 'data-test', 'name']) {
        const value = el.getAttribute(name);
        if (!value || value.includes('{{') || plain(value).includes(target)) continue;
        const selector = tag + '[' + name + '=' + JSON.stringify(value) + ']';
        if (matches(selector).length === 1) return selector;
    }
    const classes = [...el.classList].filter(name => /^[a-zA-Z][\w-]*$/.test(name) && !plain(name).includes(target));
    for (const name of classes) if (matches(tag + '.' + name).length === 1) return tag + '.' + name;
    if (classes.length) {
        const selector = tag + '.' + classes.join('.'), all = matches(selector), place = all.indexOf(el);
        if (all.length === 1) return selector;
        if (place >= 0 && place < 100) return selector + ' >> nth=' + place;
    }
    const parts = [];
    for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
        const id = node.getAttribute('id');
        if (node !== el && id && !id.includes('{{') && matches('[id=' + JSON.stringify(id) + ']').length === 1) {
            parts.unshift('[id=' + JSON.stringify(id) + ']');
            break;
        }
        const same = node.parentElement ? [...node.parentElement.children].filter(item => item.tagName === node.tagName) : [node];
        parts.unshift(node.tagName.toLowerCase() + (same.length > 1 ? ':nth-of-type(' + (same.indexOf(node) + 1) + ')' : ''));
    }
    return parts.join(' > ');
}"""


async def locate_text(page, text: str) -> str:
    """A selector for the place where this text is shown, or an empty string."""
    return str(await page.evaluate(LOCATE_TEXT_JS, text) or "")
