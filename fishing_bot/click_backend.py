"""Mouse click backends — DirectInput works better in many games/browsers."""

from __future__ import annotations

import logging
import sys

import pyautogui

logger = logging.getLogger(__name__)

_use_directinput: bool | None = None
_configured = False


def _configure_pydirectinput() -> None:
    global _configured
    if _configured:
        return
    import pydirectinput

    pydirectinput.PAUSE = 0
    pydirectinput.FAILSAFE = False
    _configured = True


def _prefer_directinput() -> bool:
    global _use_directinput
    if _use_directinput is not None:
        return _use_directinput
    if sys.platform != "win32":
        _use_directinput = False
        return False
    try:
        import pydirectinput  # noqa: F401

        _configure_pydirectinput()
        _use_directinput = True
        logger.info("Clicks: pydirectinput (DirectInput)")
    except ImportError:
        _use_directinput = False
        logger.info("Clicks: pyautogui (install pydirectinput for better game clicks)")
    return _use_directinput


def move_to(x: int, y: int, *, duration: float = 0.0) -> None:
    if _prefer_directinput():
        import pydirectinput

        pydirectinput.moveTo(int(x), int(y))
        return
    pyautogui.moveTo(x, y, duration=duration)


def click(x: int, y: int, *, duration: float = 0.0) -> None:
    ix, iy = int(x), int(y)
    move_to(ix, iy, duration=duration)
    if _prefer_directinput():
        import pydirectinput

        pydirectinput.click(ix, iy)
        logger.debug("pydirectinput.click(%d, %d)", ix, iy)
        return
    pyautogui.click(ix, iy)
    logger.debug("pyautogui.click(%d, %d)", ix, iy)
