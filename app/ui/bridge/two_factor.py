"""Two-factor codes for people: copy one from the menu of a profile, see it in the settings."""

from __future__ import annotations

import json

from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtGui import QGuiApplication

from app.services import two_factor
from app.ui.bridge.cloud_permissions import allows


class TwoFactorBridge(QObject):
    def __init__(self, state, profiles, parent=None):
        super().__init__(parent)
        self._state, self._profiles = state, profiles

    def _secret(self, profile: str) -> str:
        return two_factor.find(two_factor.variables_of(self._profiles._cached_account(profile) or {}))[1]

    @pyqtSlot(str, result=bool)
    def hasSecret(self, profile: str) -> bool:  # noqa: N802
        return bool(profile and allows(self._state, "operator") and self._secret(profile))

    @pyqtSlot(str)
    def copyCode(self, profile: str) -> None:  # noqa: N802
        secret = self._secret(profile) if allows(self._state, "operator") else ""  # a viewer of a team may not sign in
        if not secret:
            self._state.notify("This profile has no two-factor secret. Add it in the profile settings, tab Variables")
            return
        code, seconds = two_factor.code(secret)
        QGuiApplication.clipboard().setText(code)
        self._state.notify(f"Code {code} copied, it works for {seconds} s more")

    @pyqtSlot(str, result="QVariant")
    def look(self, secret: str) -> dict:
        """For the settings: the code of a secret that is being typed."""
        if not secret.strip():
            return {"state": "empty"}
        try:
            code, seconds = two_factor.code(secret)
        except ValueError:
            return {"state": "wrong"}
        return {"state": "ok", "code": code, "seconds": seconds}

    @staticmethod
    def _read(text: str):
        try:
            values = json.loads(text or "{}")
        except ValueError:
            return None
        return values if isinstance(values, dict) else None

    @pyqtSlot(str, result=str)
    def secretIn(self, variables: str) -> str:  # noqa: N802
        return two_factor.find(self._read(variables) or {})[1]

    @pyqtSlot(str, str, result=str)
    def withSecret(self, variables: str, secret: str) -> str:  # noqa: N802
        """Variables with the secret put in or taken out. Text that is not JSON is left as it is."""
        values = self._read(variables)
        if values is None:
            return variables
        name = two_factor.find(values)[0] or two_factor.KEYS[0]
        if secret.strip():
            values[name] = secret.strip()
        elif two_factor.is_secret(str(values.get(name) or "")):
            del values[name]
        return json.dumps(values, ensure_ascii=False, indent=2)
