"""Global hotkeys via Win32 RegisterHotKey (work when game/browser has focus)."""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
from ctypes import wintypes
from typing import Callable

logger = logging.getLogger(__name__)

if sys.platform != "win32":
    raise RuntimeError("hotkeys_win is Windows-only")

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_ESCAPE = 0x1B

HOTKEY_F8 = 1
HOTKEY_F9 = 2
HOTKEY_F7 = 3
HOTKEY_ESC = 4


class GlobalHotkeys:
    """Register system-wide hotkeys; callbacks run on the hotkey thread."""

    def __init__(self) -> None:
        self._handlers: dict[int, Callable[[], None]] = {}
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._registered: list[int] = []

    def bind(self, hotkey_id: int, callback: Callable[[], None]) -> None:
        self._handlers[hotkey_id] = callback

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._message_loop, name="hotkeys", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        tid = self._thread_id
        if tid:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)

    def _register_all(self) -> bool:
        vk_map = {
            HOTKEY_F8: VK_F8,
            HOTKEY_F9: VK_F9,
            HOTKEY_F7: VK_F7,
            HOTKEY_ESC: VK_ESCAPE,
        }
        self._registered.clear()
        for hid, vk in vk_map.items():
            if hid not in self._handlers:
                continue
            ok = user32.RegisterHotKey(None, hid, MOD_NOREPEAT, vk)
            if not ok:
                logger.error("RegisterHotKey failed for id=%s (maybe already used?)", hid)
                self._unregister_all()
                return False
            self._registered.append(hid)
        return True

    def _unregister_all(self) -> None:
        for hid in self._registered:
            user32.UnregisterHotKey(None, hid)
        self._registered.clear()

    def _message_loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        if not self._register_all():
            logger.error("Global hotkeys unavailable")
            return

        logger.info("Global hotkeys active (F8/F9/F7/Esc — work in game, not only in terminal)")
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    hid = int(msg.wParam)
                    handler = self._handlers.get(hid)
                    if handler:
                        try:
                            handler()
                        except Exception:
                            logger.exception("Hotkey handler error (id=%s)", hid)
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._unregister_all()
            self._thread_id = None
