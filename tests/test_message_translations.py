"""Every message that the window shows has a translation."""
import ast
import re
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
    assert message("Step 3: The browser is closed") == "Шаг 3: Браузер закрыт" and message("Step 3: {x}") == "Шаг 3: {x}" and message("Step one: a") == "Step one: a"
    assert message("Proxy check finished: 3 of 9 working") == "Проверка закончена: работают 3 из 9"


def test_results_and_errors_of_background_work_are_translated():
    """They reach the window by another way: a function returns or raises them."""
    catalog = load_catalog("ru", ROOT / "app/qml/i18n")
    files = [ROOT / "app/ui/bridge" / name for name in ("profiles.py", "move_in.py", "ai.py", "extensions.py", "glint.py")]
    files += [ROOT / "app/services" / name for name in ("profile_bulk.py", "move_in.py", "profile_batch.py", "site_visits.py", "profile_trash.py", "team_sessions.py", "shared_session.py", "cookie_formats.py")]
    missing, seen = [], 0
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Return) and node.value is not None:
                sources = [node.value]
            elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                sources = node.exc.args[:1]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_change_many":
                sources = node.args
            else:
                continue
            for text in (text.replace("{}", "7") for source in sources for text in texts(source)):
                if re.match(r"[A-Z7].* ", text) and len(text) > 8 and "<" not in text:
                    seen += 1
                    if catalog.message(text) == text:
                        missing.append(f"{path.name}:{node.lineno} {text}")
    assert seen > 60 and missing == []
