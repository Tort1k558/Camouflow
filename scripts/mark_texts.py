"""Mark visible texts in QML with qsTr() and list them. Run after adding texts: python scripts/mark_texts.py [--check]

Only values people read are marked: a string that is compared, or that names an object, page or
setting, stays as it is.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "app/qml/i18n/ru.json"
SHOWN = ("text", "label", "title", "subtitle", "placeholder", "placeholderText", "tooltip", "ToolTip.text", "hint", "description", "acceptText",
         "displayText", "empty", "note", "Accessible.name", "actionText", "caption", "message", "emptyText", "emptyTitle", "helper", "badge")
CALLS = ("ask", "notify")
STRING = re.compile(r""""(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'""")
MARKED = re.compile(r"""qsTr\(("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')\)""")
START = re.compile(r"(?<![\w.])(?:(" + "|".join(re.escape(name) for name in sorted(SHOWN, key=len, reverse=True)) + r")\s*:|[\w.]*\.(" + "|".join(CALLS) + r")\()")


def value_of(literal: str) -> str:
    if literal[0] == "'":
        literal = '"' + re.sub(r'(?<!\\)"', r'\\"', literal[1:-1]).replace("\\'", "'") + '"'
    return json.loads(literal)


def readable(value: str) -> bool:
    if not re.search(r"[A-Za-z]{2}", value) or re.match(r"(https?:|qrc:|data:|#[0-9a-f]{3,8}$|\.\.?/|<svg)", value) or re.search(r"\.(png|svg|json|csv|zip|txt)$", value):
        return False
    return bool(re.search(r"[A-Za-z][a-z]+ |^ ?[A-Z(“.,:;·]| [a-z]{2,}", value)) and not re.fullmatch(r"[A-Za-z]*[a-z][A-Z]\w*", value)


def ends(source: str, start: int, call: bool) -> int:
    """Where the value of a property (or the arguments of a call) stops."""
    depth, position = 0, start
    while position < len(source):
        string = STRING.match(source, position)
        if string:
            position = string.end()
            continue
        character = source[position]
        if character in "([{":
            depth += 1
        elif character in ")]}":
            if depth == 0:
                return position
            depth -= 1
        elif depth == 0 and not call and character == ";":
            return position
        elif depth == 0 and not call and character == "\n":
            rest = source[position:].lstrip()
            before = source[start:position].rstrip()
            if not re.match(r"[?:+&|.]", rest) and not before.endswith(("?", ":", "+", "&&", "||", "(", ",", "=")):
                return position
        position += 1
    return position


def mark(source: str) -> str:
    edits = set()
    for found in START.finditer(source):
        line = source[source.rfind("\n", 0, found.start()) + 1:found.start()]
        if line.lstrip().startswith("//") or line.count('"') % 2:
            continue
        stop = ends(source, found.end(), bool(found[2]))
        for string in STRING.finditer(source, found.end(), stop):
            before, after = source[max(0, string.start() - 24):string.start()], source[string.end():string.end() + 12]
            if re.search(r"[=!]==?\s*$|qsTr\(\s*$|(indexOf|includes|startsWith|endsWith|replace|split|join|formatDateTime|formatDate|value|setValue|state|open\w*|get\w*|find\w*|setPage)\(\s*$|\[\s*$", before):
                continue
            if re.match(r"\s*(===?|!==?|\]|:\s*[^?]*:)", after) and not re.match(r"\s*:\s", after):
                continue
            if re.search(r"[{,]\s*$", before) and re.match(r"\s*:", after):
                continue  # a key of a table
            if readable(value_of(string[0])):
                edits.add((string.start(), string.end()))
    for start, end in sorted(edits, reverse=True):
        source = source[:start] + "qsTr(" + source[start:end] + ")" + source[end:]
    return source


def texts() -> dict[str, str]:
    """Every marked text with the first file that uses it."""
    result: dict[str, str] = {}
    for path in sorted((ROOT / "app/qml").rglob("*.qml")):
        for found in MARKED.finditer(path.read_text(encoding="utf-8-sig")):
            result.setdefault(value_of(found[1]), path.name)
    return result


def main() -> None:
    changed = []
    for path in sorted((ROOT / "app/qml").rglob("*.qml")):
        raw = path.read_bytes().decode("utf-8")
        marked = mark(raw)
        if marked != raw:
            changed.append(path.name)
            if "--check" not in sys.argv:
                path.write_bytes(marked.encode("utf-8"))
    known = json.loads(CATALOG.read_text(encoding="utf-8")) if CATALOG.exists() else {}
    missing = [text for text in texts() if text not in known]
    print(f"{len(changed)} files need marks, {len(texts())} texts, {len(missing)} without a translation")
    if "--check" in sys.argv and (changed or missing):
        raise SystemExit("\n".join(["Run python scripts/mark_texts.py and add translations to app/qml/i18n/ru.json:", *changed, *missing[:40]]))


if __name__ == "__main__":
    main()
