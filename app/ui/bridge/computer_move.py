"""Menu items that carry many profiles to another computer."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QObject, QUrl, pyqtSlot

from app.services import computer_move, extension_move, workspace_move
from app.services.server_client import get_server_session


def _failures(failed) -> str:
    return "; ".join(f"{name}: {why}" for name, why in failed[:3]) + ("..." if len(failed) > 3 else "")


class ComputerMoveBridge(QObject):
    def __init__(self, state, operations, parent=None):
        super().__init__(parent)
        self._state, self._operations = state, operations

    def _told(self, done: int, total: int) -> None:
        if total > 1:
            self._operations.uiCall.emit(lambda: self._state.notify(f"Profile {done + 1} of {total}"))

    def _local(self) -> bool:
        if get_server_session().enabled:
            self._state.notify("Switch to local mode to move local profiles")
            return False
        return True

    @pyqtSlot("QVariantList", str, bool)
    def save(self, names, folder: str, workspace: bool) -> None:
        names = [str(name) for name in names]
        if not names or not self._local():
            return
        place = Path(QUrl(folder).toLocalFile())

        def work():
            done, failed = computer_move.save(names, place, self._told)
            try:
                extension_move.save(names, place)
            except (OSError, ValueError) as error:
                failed.append((extension_move.FILE, str(error)))
            if workspace:
                try:
                    workspace_move.save(place)
                except OSError as error:
                    failed.append((workspace_move.FILE, str(error)))
            if failed:
                return f"Archived profiles: {done} of {len(names)}. Not archived: {_failures(failed)}"
            return f"Archived profiles: {done}. Take the folder to the other computer"
        self._operations._background(names, work)

    @pyqtSlot(str)
    def restore(self, folder: str) -> None:
        if not self._local():
            return
        place = Path(QUrl(folder).toLocalFile())
        more = (place / workspace_move.FILE).is_file()
        try:
            planned, unread = computer_move.plan(place)
            older = computer_move.older_copies(place)
        except (OSError, ValueError) as error:
            self._state.notify(str(error))
            return
        if not planned and not more:
            self._state.notify("There are no profile archives in this folder")
            return

        def work():
            names = computer_move.originals(planned)
            done, failed = computer_move.restore(planned, self._told)
            failed = [*unread, *failed]
            brought = 0
            try:
                brought = extension_move.restore(place)
            except ValueError as error:
                failed.append((extension_move.FILE, str(error)))
            told = f" Added extensions: {brought}. Look at them and switch them on on the Extensions page." if brought else ""
            if older and not failed:
                told = f" Older copies of the same profiles were left in the folder: {older}.{told}"
            if more:
                try:
                    added = workspace_move.restore(place, names)
                    if not failed:
                        return f"Restored profiles: {done}. Added scenarios: {added['scenarios']}, proxies: {added['proxies']}, variables: {added['variables']}{'.' + told if told else ''}"
                except ValueError as error:
                    failed.append((workspace_move.FILE, str(error)))
            if failed:
                return f"Restored profiles: {done} of {len(planned) + len(unread)}. Not restored: {_failures(failed)}"
            return f"Restored profiles: {done}{'.' + told if told else ''}"
        self._operations._background(list(planned.values()), work)
