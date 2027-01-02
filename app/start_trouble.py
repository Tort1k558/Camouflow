"""When the program cannot start at all, the person sees why, in plain words. Before, the built program showed
a window of its builder with lines of code in English.

The texts are here in both languages, because at that moment nothing else may be readable.
"""
from __future__ import annotations

import logging
import os
import tempfile
import traceback
from pathlib import Path
from typing import Tuple

LOGGER = logging.getLogger(__name__)
TEXTS = {
    "full": ("There is no free space on the disk where CamouFlow keeps its data. Free some space and start it again.\n\nFolder: {folder}",
             "На диске, где CamouFlow хранит данные, кончилось место. Освободите его и запустите программу снова.\n\nПапка: {folder}"),
    "forbidden": ("Windows does not let CamouFlow write into its folder. Most often it is the antivirus or Controlled folder access in Windows Security: allow CamouFlow there. Your profiles are not touched.\n\nFolder: {folder}",
                  "Windows не даёт CamouFlow писать в свою папку. Чаще всего это антивирус или «Контролируемый доступ к папкам» в «Безопасности Windows»: разрешите там CamouFlow. Ваши профили не тронуты.\n\nПапка: {folder}"),
    "other": ("CamouFlow could not start. Your profiles are not touched. Install the program over the present one from camouflow.site. If it does not help, tell us in the discussions on GitHub and attach this file:\n{report}\n\n{reason}",
              "CamouFlow не смог запуститься. Ваши профили не тронуты. Установите программу с camouflow.site поверх нынешней. Если не поможет, напишите нам в обсуждениях на GitHub и приложите этот файл:\n{report}\n\n{reason}"),
}


def kind_of(error: BaseException) -> str:
    """The cause may lie deeper: storage tells of it in words of its own."""
    seen = set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, OSError):
            if current.errno == 28 or getattr(current, "winerror", None) in (39, 112):
                return "full"
            if isinstance(current, PermissionError) or current.errno in (13, 30):
                return "forbidden"
        current = current.__cause__ or current.__context__  # type: ignore[assignment]
    return "other"


def _russian() -> bool:
    chosen = os.environ.get("CAMOUFLOW_LANGUAGE", "")
    try:
        from app.storage.db import db_get_setting

        chosen = chosen or str(db_get_setting("interface_language") or "")
    except Exception:
        pass
    if not chosen:
        from PyQt6.QtCore import QLocale

        chosen = QLocale.system().name()
    return chosen.lower().startswith(("ru", "be", "kk"))  # as the window itself chooses


def _report(error: BaseException) -> str:
    path = Path(tempfile.gettempdir()) / "CamouFlow-start.txt"
    try:
        from app.services.diagnostics import redact
        from app.version import APP_VERSION

        path.write_text(redact(f"CamouFlow {APP_VERSION}\n" + "".join(traceback.format_exception(error))), encoding="utf-8")
        return str(path)
    except Exception:
        return ""


def words(error: BaseException, folder: str, russian: bool, report: str = "") -> str:
    reason = f"{type(error).__name__}: {str(error).splitlines()[0] if str(error) else ''}"[:300]
    return TEXTS[kind_of(error)][1 if russian else 0].format(folder=folder, report=report, reason=reason)


def show(error: BaseException) -> Tuple[str, int]:
    LOGGER.error("CamouFlow could not start", exc_info=error)
    from PyQt6.QtWidgets import QApplication, QMessageBox

    from app.storage import db

    holder = QApplication.instance() or QApplication(["CamouFlow"])
    text = words(error, str(db.DATA_ROOT), _russian(), _report(error) if kind_of(error) == "other" else "")
    QMessageBox.critical(None, "CamouFlow", text)
    del holder
    return text, 1
