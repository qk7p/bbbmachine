"""Click-through debug overlay — small region over game, not full monitor."""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
import tkinter as tk
from dataclasses import dataclass, field

from fishing_bot.config import BotConfig, Rect
from fishing_bot.monitor_util import get_monitor

logger = logging.getLogger(__name__)

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
LWA_COLORKEY = 0x00000001

HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
_PIN_FLAGS = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW

# Win32 color key (BGR 0x00BBGGRR) — must match tk background
COLORKEY_HEX = "#010101"
COLORKEY_REF = 0x00010101


@dataclass
class OverlaySnapshot:
    phase: str = "idle"
    catch_screen: bool = False
    fish_screen: tuple[int, int] | None = None
    fish_candidate_screen: tuple[int, int] | None = None
    slider_screen: tuple[int, int] | None = None
    last_click_screen: tuple[int, int] | None = None
    last_click_label: str = ""
    status: str = ""


@dataclass
class _OverlayState:
    snapshot: OverlaySnapshot = field(default_factory=OverlaySnapshot)
    active: bool = True  # window visible (debug mode on)
    show_details: bool = True  # F7: crosses, HUD, phase highlights


def _screen_rect(config: BotConfig, rect: Rect) -> tuple[int, int, int, int]:
    mon = get_monitor(config.monitor)
    left = mon["left"] + rect.left
    top = mon["top"] + rect.top
    return left, top, rect.width, rect.height


def _union_bounds(
    *rects: tuple[int, int, int, int],
    pad: int = 48,
    monitor: dict[str, int] | None = None,
) -> tuple[int, int, int, int]:
    """Screen (left, top, width, height) covering all rects + padding."""
    left = min(r[0] for r in rects) - pad
    top = min(r[1] for r in rects) - pad
    right = max(r[0] + r[2] for r in rects) + pad
    bottom = max(r[1] + r[3] for r in rects) + pad

    if monitor:
        ml, mt = monitor["left"], monitor["top"]
        mr, mb = ml + monitor["width"], mt + monitor["height"]
        left = max(left, ml)
        top = max(top, mt)
        right = min(right, mr)
        bottom = min(bottom, mb)

    width = max(200, right - left)
    height = max(120, bottom - top)
    return left, top, width, height


def _setup_click_through(hwnd: int) -> None:
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    style |= WS_EX_LAYERED
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    user32.SetLayeredWindowAttributes(hwnd, COLORKEY_REF, 0, LWA_COLORKEY)
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    style |= (
        WS_EX_TRANSPARENT
        | WS_EX_TOOLWINDOW
        | WS_EX_TOPMOST
        | WS_EX_NOACTIVATE
    )
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)


def _pin_topmost(hwnd: int) -> None:
    """Keep overlay above browser (Chrome steals topmost on focus)."""
    if sys.platform != "win32":
        return
    ctypes.windll.user32.SetWindowPos(
        hwnd,
        HWND_TOPMOST,
        0,
        0,
        0,
        0,
        _PIN_FLAGS,
    )


def _tk_hwnd(root: tk.Tk) -> int:
    """HWND for layered-window APIs (tk on Windows)."""
    if sys.platform != "win32":
        return int(root.winfo_id())
    hwnd = int(root.winfo_id())
    parent = ctypes.windll.user32.GetParent(hwnd)
    return int(parent) if parent else hwnd


class DebugOverlay:
    """Draws ROI frames and markers in a small topmost strip over the game."""

    def __init__(self, config: BotConfig) -> None:
        self._config = config
        self._state = _OverlayState()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._root: tk.Tk | None = None
        self._canvas: tk.Canvas | None = None
        self._win_origin = (0, 0)
        self._win_w = 800
        self._win_h = 600
        self._water_screen = _screen_rect(config, config.water)
        self._slider_screen = _screen_rect(config, config.slider)
        self._monitor = get_monitor(config.monitor)
        bounds = _union_bounds(
            self._water_screen,
            self._slider_screen,
            pad=56,
            monitor=self._monitor,
        )
        self._win_origin = (bounds[0], bounds[1])
        self._win_w = bounds[2]
        self._win_h = bounds[3]
        self._hwnd: int | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run_ui, name="debug-overlay", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._state.active = False
        if self._root is not None:
            try:
                self._root.after(0, self._root.destroy)
            except tk.TclError:
                pass

    def set_enabled(self, enabled: bool) -> None:
        """Show or hide detection markers (ROI frames stay visible)."""
        with self._lock:
            self._state.show_details = enabled
        logger.info(
            "Debug markers %s (water/slider frames always shown)",
            "on" if enabled else "off",
        )

    def toggle(self) -> bool:
        with self._lock:
            self._state.show_details = not self._state.show_details
            return self._state.show_details

    def is_enabled(self) -> bool:
        with self._lock:
            return self._state.show_details

    def push(self, **kwargs: object) -> None:
        with self._lock:
            snap = self._state.snapshot
            for key, value in kwargs.items():
                if hasattr(snap, key):
                    setattr(snap, key, value)

    def mark_click(self, x: int, y: int, label: str) -> None:
        self.push(
            last_click_screen=(x, y),
            last_click_label=label,
        )

    def _run_ui(self) -> None:
        try:
            ox, oy = self._win_origin
            ww, wh = self._win_w, self._win_h

            root = tk.Tk()
            self._root = root
            root.title("FishingBot Debug")
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.configure(bg=COLORKEY_HEX)
            root.geometry(f"{ww}x{wh}+{ox}+{oy}")

            canvas = tk.Canvas(
                root,
                width=ww,
                height=wh,
                bg=COLORKEY_HEX,
                highlightthickness=0,
            )
            canvas.pack(fill=tk.BOTH, expand=True)
            self._canvas = canvas

            root.update_idletasks()
            self._hwnd = _tk_hwnd(root)
            _setup_click_through(self._hwnd)
            _pin_topmost(self._hwnd)

            self._schedule_redraw()
            root.mainloop()
        except Exception:
            logger.exception("Debug overlay failed")
        finally:
            self._root = None
            self._canvas = None

    def _schedule_redraw(self) -> None:
        if self._root is None:
            return
        try:
            self._redraw()
            self._root.after(50, self._schedule_redraw)
        except tk.TclError:
            pass

    def _redraw(self) -> None:
        canvas = self._canvas
        root = self._root
        if canvas is None:
            return

        if root is not None:
            try:
                root.attributes("-topmost", True)
                root.lift()
            except tk.TclError:
                pass
        if self._hwnd:
            _pin_topmost(self._hwnd)

        with self._lock:
            if not self._state.active:
                return
            show_details = self._state.show_details
            snap = self._state.snapshot

        canvas.delete("all")

        ox, oy = self._win_origin

        def to_local(screen_x: int, screen_y: int) -> tuple[int, int]:
            return screen_x - ox, screen_y - oy

        def draw_rect(
            screen_rect: tuple[int, int, int, int],
            outline: str,
            width: int = 2,
            label: str = "",
        ) -> None:
            l, t, w, h = screen_rect
            x1, y1 = to_local(l, t)
            x2, y2 = to_local(l + w, t + h)
            canvas.create_rectangle(x1, y1, x2, y2, outline=outline, width=width)
            if label:
                canvas.create_text(
                    x1 + 4,
                    y1 + 4,
                    anchor="nw",
                    text=label,
                    fill=outline,
                    font=("Segoe UI", 9, "bold"),
                )

        def draw_cross(screen_x: int, screen_y: int, color: str, size: int = 14) -> None:
            lx, ly = to_local(screen_x, screen_y)
            canvas.create_line(lx - size, ly, lx + size, ly, fill=color, width=2)
            canvas.create_line(lx, ly - size, lx, ly + size, fill=color, width=2)
            canvas.create_oval(lx - 5, ly - 5, lx + 5, ly + 5, outline=color, width=2)

        wl, wt, ww, wh = self._water_screen
        sl, st, sw, sh = self._slider_screen
        draw_rect(
            self._water_screen,
            "#00FFFF",
            2,
            f"WATER {ww}x{wh}",
        )
        draw_rect(
            self._slider_screen,
            "#FFFF00",
            2,
            f"SLIDER {sw}x{sh}",
        )

        if not show_details:
            return

        phase = snap.phase
        if phase == "hunt_fish":
            draw_rect(self._water_screen, "#00FF00", 3)
        if phase == "hunt_slider":
            draw_rect(self._slider_screen, "#FF8800", 3)

        if snap.catch_screen:
            wl, wt, ww, wh = self._water_screen
            lx, ly = to_local(wl + ww // 2, wt + 16)
            canvas.create_text(
                lx, ly, text="CATCH (skip)", fill="#FF4444", font=("Segoe UI", 10, "bold")
            )

        if snap.fish_candidate_screen and snap.fish_screen is None:
            x, y = snap.fish_candidate_screen
            draw_cross(x, y, "#FFAA00", size=10)

        if snap.fish_screen:
            x, y = snap.fish_screen
            draw_cross(x, y, "#00FF00", size=16)

        if snap.slider_screen:
            x, y = snap.slider_screen
            draw_cross(x, y, "#FF00FF", size=16)

        if snap.last_click_screen:
            x, y = snap.last_click_screen
            lx, ly = to_local(x, y)
            canvas.create_oval(lx - 8, ly - 8, lx + 8, ly + 8, outline="#FFFFFF", width=2)

        hud = f"{phase}"
        if snap.status:
            hud += f" | {snap.status}"
        canvas.create_text(
            8, 8, anchor="nw", text=hud, fill="#FFFFFF", font=("Segoe UI", 9, "bold")
        )
