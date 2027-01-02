import json
from typing import Callable, Dict, Optional


class SharedVarsManager:
    """Singleton-like manager to keep shared vars consistent across executors."""

    _instance: Optional["SharedVarsManager"] = None

    def __init__(self) -> None:
        self.store: Dict[str, object] = {}
        self._subscribers: list[Callable[[Dict[str, object]], None]] = []
        self._loaded: Dict[str, object] = {}  # as the settings had it the last time

    @classmethod
    def instance(cls) -> "SharedVarsManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def set_store(self, mapping: Optional[Dict[str, object]]) -> Dict[str, object]:
        if mapping is None:
            self.store = {}
        else:
            self.store = mapping
        self._notify()
        return self.store

    def reload(self) -> None:
        """Before a run: what the person has changed in the settings. What scenarios have changed since then stays."""
        from app.storage import db
        with db._STORAGE_LOCK:
            try:
                rows = json.loads(db.db_get_setting("shared_variables") or "{}")
            except (OSError, ValueError):
                return
            if not isinstance(rows, dict):
                return
            fresh = {str(key): row.get("value", "") if isinstance(row, dict) else row for key, row in rows.items()}
            for key in set(self._loaded) - set(fresh):
                self.store.pop(key, None)
            self.store.update({key: value for key, value in fresh.items() if key not in self._loaded or self._loaded[key] != value})
            self._loaded = fresh

    def all(self) -> Dict[str, object]:
        return self.store

    def get(self, key: str, default=None):
        return self.store.get(key, default)

    def pop_first(self, key: str):
        from app.storage.db import _STORAGE_LOCK
        with _STORAGE_LOCK:
            value = self.get(key, "")
            rows = value if isinstance(value, list) else str(value or "").replace("\r\n", "\n").splitlines()
            rows = [str(row).strip() for row in rows if str(row).strip()]
            if not rows:
                raise ValueError(f"No items in shared var {key}")
            first = rows.pop(0)
            remaining = "\n".join(rows)
            self.set(key, remaining)
            return first, remaining

    def set(self, key: str, value: object) -> None:
        self.store[key] = value
        self._notify()

    def subscribe(self, callback: Callable[[Dict[str, object]], None]) -> None:
        if callback not in self._subscribers:
            self._subscribers.append(callback)

    def unsubscribe(self, callback: Callable[[Dict[str, object]], None]) -> None:
        if callback in self._subscribers:
            self._subscribers.remove(callback)

    def _notify(self) -> None:
        for callback in list(self._subscribers):
            try:
                callback(dict(self.store))
            except Exception:
                continue
