"""Every message that the window shows has a translation."""
import ast
from pathlib import Path

from app.ui.language import load_catalog

ROOT = Path(__file__).resolve().parents[1]
SHOWN_BY = {"_emit_message", "_say", "notify", "_notify"}


def texts(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.JoinedStr):
        yield "".join(part.value if isinstance(part, ast.Constant) else "7" for part in node.values)
    elif isinstance(node, ast.IfExp):
        yield from [*texts(node.body), *texts(node.orelse)]


def test_messages_of_the_program_are_translated():
    catalog = load_catalog("ru", ROOT / "app/qml/i18n")
    missing, seen = [], 0
    for path in sorted((ROOT / "app/ui/bridge").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in SHOWN_BY:
                for text in (text for argument in node.args[:1] for text in texts(argument)):
                    seen += 1
                    if " " in text.strip() and catalog.message(text) == text:
                        missing.append(f"{path.name}:{node.lineno} {text}")
    assert seen > 150 and missing == []


def test_numbers_and_names_stay_in_their_places():
    message = load_catalog("ru", ROOT / "app/qml/i18n").message
    assert message("Added 1000 proxies to Big") == "Добавлено прокси: 1000. Группа: Big"
    assert message("Checking 5 proxies") == "Проверяем прокси: 5" and message("Checking 5 proxies; 2 quarantined") == "Проверяем прокси: 5. В карантине: 2"
    assert message("Proxy check finished: 3 of 9 working") == "Проверка закончена: работают 3 из 9"
