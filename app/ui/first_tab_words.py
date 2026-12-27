"""Words of the first tab in the language of the program."""

from __future__ import annotations

from typing import Dict

from PyQt6.QtCore import QCoreApplication

WORDS = {"profile": "Browser profile", "browser": "Browser", "proxy": "Proxy", "on": "Connected", "off": "None. Sites see the address of this computer",
         "address": "Address that sites see", "next": "Type the address of a site above. Sign-ins are kept for the next time."}


def first_tab_words() -> Dict[str, str]:
    return {key: QCoreApplication.translate("FirstTab", text) for key, text in WORDS.items()}
