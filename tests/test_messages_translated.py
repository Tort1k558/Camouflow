"""Every message that the program makes for a person has a Russian text. Messages of the API and for AI agents stay in English."""
import ast
import itertools
import re
from pathlib import Path

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtQml import QQmlEngine

from app.ui.language import LanguageBridge

APP = Path(__file__).resolve().parents[1] / "app"
SAY = {"_emit_message", "_notify", "notify", "report", "_report", "ask", "_set_auth_status", "_say"}
ERRORS = {"ValueError", "RuntimeError", "PermissionError"}
STATES = {"_status", "_error", "_problem", "_state_text", "_message"}  # shown on a page until the next one
FOR_SCRIPTS = {"api.py", "mcp_server.py", "local_api.py"}


def forms(node):
    """Every form that a message can take; a value becomes 7."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    if isinstance(node, ast.JoinedStr):
        parts = [[v.value] if isinstance(v, ast.Constant) else forms(v.value) or ["7"] if isinstance(v.value, (ast.IfExp, ast.Constant, ast.JoinedStr)) else ["7"] for v in node.values]
        return ["".join(part) for part in itertools.islice(itertools.product(*parts), 8)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [a + b for a in forms(node.left) or ["7"] for b in forms(node.right) or ["7"]][:8]
    if isinstance(node, ast.IfExp):
        return forms(node.body) + forms(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [text for value in node.values for text in forms(value)]
    return []


def messages(path):
    ui = path.is_relative_to(APP / "ui")
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
        if isinstance(node, ast.Call) and node.args:
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if ui and name in SAY or name in ERRORS or name == "warn" and "recorder" in path.name:
                yield from ((node.lineno, text) for text in forms(node.args[0]))
        elif isinstance(node, ast.Assign) and ui and any(isinstance(target, ast.Attribute) and target.attr in STATES for target in node.targets):
            yield from ((node.lineno, text) for text in forms(node.value))
        elif isinstance(node, ast.Return) and ui and isinstance(node.value, (ast.JoinedStr, ast.BinOp)):
            yield from ((node.lineno, text) for text in forms(node.value))


def page_warnings():
    """The recorder tells them from inside of a page."""
    text = (APP / "services" / "scenario_recorder.py").read_text(encoding="utf-8")
    return re.findall(r"warning: '([^']+)'", text)


def test_every_message_has_a_translation():
    app = QCoreApplication.instance() or QCoreApplication([])
    engine = QQmlEngine()
    language = LanguageBridge(engine, APP / "qml" / "i18n")
    before = language.current
    language.choose("ru")
    try:
        missing = [f"{path.name}:{line} {text}" for folder in ("ui", "services") for path in sorted((APP / folder).rglob("*.py")) if path.name not in FOR_SCRIPTS
                   for line, text in messages(path) if len(re.findall(r"[A-Za-z]{3,}", text)) >= 2 and " " in text and language.message(text) == text]
        assert page_warnings()
        assert language.message("Login failed: 401: Invalid credentials") == "Не удалось войти: Неверная почта или пароль"
        missing += [text for text in page_warnings() if language.message(text) == text]
    finally:
        language.choose(before)
    assert app is not None and missing == []
