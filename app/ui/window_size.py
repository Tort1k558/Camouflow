"""The size of the window at the start: Full HD at 125 or 150 percent leaves less room than the program would like."""

from __future__ import annotations

from typing import Any, Tuple

FRAME = (16, 40)  # borders and the title that Windows adds


def fitted(wanted: Tuple[int, int], room: Tuple[int, int], least: Tuple[int, int]) -> Tuple[int, int, bool]:
    """Width, height and whether to open maximized. The size is for the time when the person restores the window."""
    width, height = (max(low, min(want, have - frame)) for want, have, frame, low in zip(wanted, room, FRAME, least))
    return width, height, (width, height) != tuple(wanted)


def fit(window: Any) -> None:
    screen = window.screen()
    if screen is None:
        return
    room = screen.availableGeometry()
    width, height, tight = fitted((window.width(), window.height()), (room.width(), room.height()), (window.minimumWidth(), window.minimumHeight()))
    if not tight:
        return
    window.resize(width, height)
    window.setPosition(room.x() + max(0, (room.width() - width) // 2), room.y() + max(FRAME[1] - 8, (room.height() - height + FRAME[1]) // 2))
    window.showMaximized()
