"""Logs bridge for QML."""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import List, Tuple

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.services.diagnostics import redact_secrets
from app.storage.db import DATA_ROOT
from app.ui.bridge.models import DictListModel
from app.ui.bridge.background import BackgroundRead

_LINE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?)\s+([A-Z]+)\s+(.*)$", re.S)

# Ordinary steps inside a browser start. They stay in the file and in the archive for support; for a person each of
# them repeats a line that is already there. Warnings and errors are always shown.
_INSIDE = re.compile(r"\w+ context started for |Closing \w+ resources for |Browser closed detected for |(?:Timezone|Locale) detected via |Launching \w+ for .+ with kwargs"
                     r"|Local proxy(?: started|:)|Camoufox fingerprint saved |Restored \d+ cookies |End step triggered|The first tab stayed empty")

MAX_ROWS = 500
MAX_FILE = 1024 * 1024
READ_BYTES = 256 * 1024


def _split_line(line: str) -> Tuple[str, str, str]:
    """Split 'timestamp LEVEL message' into parts; falls back to the raw line."""
    match = _LINE_RE.match(line)
    if match:
        return match.group(1).replace("T", " "), match.group(2), match.group(3)
    return "", "", line


def _row(moment: str, level: str, message: str, text: str) -> dict:
    lines = message.rstrip().splitlines() or [""]
    if len(lines) > 6:  # a traceback: what happened and where it ended
        lines = [lines[0], "...", *lines[-3:]]
    return {"level": level, "text": text.rstrip(), "time": moment[5:19], "message": "\n".join(lines)}


class _QmlLogHandler(logging.Handler):
    def __init__(self, bridge: "LogsBridge") -> None:
        super().__init__()
        self._bridge = bridge

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._bridge.append(self.format(record), record.levelname)
        except Exception:
            pass


class LogsBridge(QObject):
    modelChanged = pyqtSignal()
    textChanged = pyqtSignal()
    countsChanged = pyqtSignal()
    _received = pyqtSignal(str, str)

    def __init__(self, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._model = DictListModel(["level", "text", "time", "message"], parent=self)
        self._rows: List[dict] = []
        self._recent: List[dict] = []
        self._received.connect(self._add)
        self._text = ""
        self._level_filter = "all"
        self._counts = {"all": 0, "errors": 0, "warnings": 0}
        self._app_state = app_state
        self._install_handler()
        self.refresh()
        if app_state is not None:
            app_state.refreshRequested.connect(self.refresh)

    @pyqtProperty(QObject, constant=True)
    def model(self) -> QObject:
        return self._model

    @pyqtProperty(str, notify=textChanged)
    def text(self) -> str:
        return self._text

    @pyqtProperty(str, notify=countsChanged)
    def levelFilter(self) -> str:  # noqa: N802
        return self._level_filter

    @pyqtProperty(int, notify=countsChanged)
    def errorCount(self) -> int:  # noqa: N802
        return self._counts["errors"]

    @pyqtProperty(int, notify=countsChanged)
    def warningCount(self) -> int:  # noqa: N802
        return self._counts["warnings"]

    @pyqtProperty(int, notify=countsChanged)
    def totalCount(self) -> int:  # noqa: N802
        return self._counts["all"]

    @pyqtSlot(str)
    def setLevelFilter(self, level: str) -> None:  # noqa: N802
        value = str(level or "all").lower()
        if value not in {"all", "errors", "warnings"}:
            value = "all"
        if value == self._level_filter:
            return
        self._level_filter = value
        self._apply()
        self.countsChanged.emit()

    def _apply(self) -> None:
        rows = [row for row in self._rows if row["level"] != "INFO" or not _INSIDE.match(row["message"])]
        if self._level_filter == "errors":
            shown = [row for row in rows if row["level"] == "ERROR"]
        elif self._level_filter == "warnings":
            shown = [row for row in rows if row["level"] in {"WARNING", "ERROR"}]
        else:
            shown = rows
        self._counts = {
            "all": len(rows),
            "errors": sum(1 for row in rows if row["level"] == "ERROR"),
            "warnings": sum(1 for row in rows if row["level"] in {"WARNING", "ERROR"}),
        }
        self._model.set_rows(list(reversed(shown[-200:])))

    def _install_handler(self) -> None:
        root = logging.getLogger()
        for handler in root.handlers:
            if isinstance(handler, _QmlLogHandler):
                return
        handler = _QmlLogHandler(self)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        root.addHandler(handler)

    def append(self, text: str, level: str = "INFO") -> None:
        """Add a formatted log line. Any thread may call this; the table changes on the main one."""
        self._received.emit(str(text), str(level))

    @pyqtSlot(str)
    def report(self, text: str) -> None:
        """Add a message of the application itself."""
        text = str(text)
        failed = text.startswith(("Cannot ", "Could not ")) or " failed" in text
        self.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'ERROR' if failed else 'INFO'} {text}")

    @pyqtSlot(str, str)
    def _add(self, text: str, level: str) -> None:
        text = redact_secrets(text)
        moment, parsed_level, message = _split_line(text)
        if not moment:
            moment, parsed_level, message = time.strftime("%Y-%m-%d %H:%M:%S"), level, text
            text = f"{moment} {level} {text}"
        self._write(text)
        row = _row(moment, parsed_level, message, text)
        self._recent.append(row)
        self._rows = [*self._rows, row][-MAX_ROWS:]
        self._show()

    def _write(self, text: str) -> None:
        path = DATA_ROOT / "logs" / "app.log"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > MAX_FILE:
                os.replace(path, path.with_name("app.previous.log"))
            with path.open("a", encoding="utf-8", errors="replace") as output:
                output.write(text.rstrip() + "\n")
        except OSError:
            pass  # reporting this through logging would come back here

    def _show(self) -> None:
        self._apply()
        self._text = "\n".join(row["text"] for row in self._rows)
        self.modelChanged.emit()
        self.textChanged.emit()
        self.countsChanged.emit()

    @pyqtSlot()
    def refresh(self) -> None:
        if not hasattr(self, "_read"):
            self._read = BackgroundRead(self, self._apply_refresh, lambda error: None)
        self._recent = []
        self._read.submit(self._fetch_refresh)

    @staticmethod
    def _fetch_refresh(session):
        """Events from the file, which already contains the lines also written to proxy.log."""
        rows: List[dict] = []
        for name in ("app.previous.log", "app.log"):
            try:
                with (DATA_ROOT / "logs" / name).open("rb") as source:
                    size = source.seek(0, 2)
                    source.seek(max(0, size - READ_BYTES))
                    lines = source.read().decode("utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in lines[1:] if size > READ_BYTES else lines:
                moment, level, message = _split_line(line)
                if moment:
                    rows.append({"time": moment, "level": level, "lines": [message], "text": line})
                elif rows:  # the rest of a longer message, such as a traceback
                    rows[-1]["lines"].append(line)
                    rows[-1]["text"] += "\n" + line
        return [_row(row["time"], row["level"], "\n".join(row["lines"]), row["text"]) for row in rows[-MAX_ROWS:]]

    def _apply_refresh(self, rows):
        # Events that arrived while the file was being read.
        known = {row["text"] for row in rows}
        self._rows = [*rows, *(row for row in self._recent if row["text"] not in known)][-MAX_ROWS:]
        self._show()

    @pyqtSlot(str)
    def exportDiagnostics(self, destination: str) -> None:  # noqa: N802
        """Save a support archive: versions, counts and redacted logs."""
        from PyQt6.QtCore import QUrl

        try:
            from app.services.diagnostics import export_diagnostics

            path = Path(QUrl(destination).toLocalFile() if destination.startswith("file:") else destination)
            saved = export_diagnostics(path, self._text)
            message = f"Diagnostics saved: {saved.name}. Review app.log and proxy.log before sharing."
        except Exception as exc:
            message = f"Cannot save diagnostics: {exc}"
        if self._app_state is not None:
            self._app_state.notify(message)

    @pyqtSlot()
    def clear(self) -> None:
        self._rows = []
        self._text = ""
        self._apply()
        self.modelChanged.emit()
        self.textChanged.emit()
        self.countsChanged.emit()
