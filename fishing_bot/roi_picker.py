"""Interactive ROI selection with tkinter (reliable on Windows)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import cv2
import numpy as np
from PIL import Image, ImageTk


class RoiPicker:
    """Pick one rectangle on an image; returns coords in original image space."""

    def __init__(
        self,
        frame_bgr: np.ndarray,
        title: str,
        *,
        max_width: int = 1600,
        monitor: dict[str, int] | None = None,
    ) -> None:
        self._frame = frame_bgr
        self._title = title
        h, w = frame_bgr.shape[:2]
        self._scale = 1.0
        if w > max_width:
            self._scale = max_width / w

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)
        disp_w = int(w * self._scale)
        disp_h = int(h * self._scale)
        if self._scale != 1.0:
            pil = pil.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
        self._pil = pil
        self._disp_w = disp_w
        self._disp_h = disp_h

        self._start: tuple[int, int] | None = None
        self._rect_id: int | None = None
        self._result: tuple[int, int, int, int] | None = None
        self._cancelled = False
        self._monitor = monitor

    def run(self) -> tuple[int, int, int, int] | None:
        root = tk.Tk()
        root.title(self._title)
        root.configure(bg="#2b2b2b")
        root.resizable(True, True)

        header = ttk.Label(
            root,
            text=(
                f"{self._title}\n"
                "Зажмите ЛКМ и тяните прямоугольник. "
                "Enter / кнопка «Подтвердить» — сохранить. Esc — отмена."
            ),
            justify=tk.CENTER,
            padding=8,
        )
        header.pack(fill=tk.X)

        frame = ttk.Frame(root, padding=4)
        frame.pack(fill=tk.BOTH, expand=True)

        self._photo = ImageTk.PhotoImage(self._pil)
        self._canvas = tk.Canvas(
            frame,
            width=self._disp_w,
            height=self._disp_h,
            highlightthickness=1,
            highlightbackground="#555",
            cursor="crosshair",
        )
        self._canvas.pack()
        self._canvas.create_image(0, 0, anchor=tk.NW, image=self._photo)

        self._canvas.bind("<ButtonPress-1>", self._on_press)
        self._canvas.bind("<B1-Motion>", self._on_drag)
        self._canvas.bind("<ButtonRelease-1>", self._on_release)

        btn_row = ttk.Frame(root, padding=8)
        btn_row.pack(fill=tk.X)

        ttk.Button(btn_row, text="Подтвердить (Enter)", command=self._confirm).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_row, text="Сброс", command=self._reset).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_row, text="Отмена (Esc)", command=self._cancel).pack(
            side=tk.RIGHT, padx=4
        )

        root.bind("<Return>", lambda _e: self._confirm())
        root.bind("<Escape>", lambda _e: self._cancel())
        root.protocol("WM_DELETE_WINDOW", self._cancel)

        root.attributes("-topmost", True)
        root.update_idletasks()
        win_w = root.winfo_width()
        win_h = root.winfo_height()
        if self._monitor:
            mx = self._monitor["left"]
            my = self._monitor["top"]
            mw = self._monitor["width"]
            mh = self._monitor["height"]
            x = mx + max(0, (mw - win_w) // 2)
            y = my + max(0, (mh - win_h) // 2)
        else:
            sw = root.winfo_screenwidth()
            sh = root.winfo_screenheight()
            x = max(0, (sw - win_w) // 2)
            y = max(0, (sh - win_h) // 2)
        root.geometry(f"+{x}+{y}")
        root.lift()
        root.attributes("-topmost", True)
        root.after(100, lambda: (root.lift(), root.focus_force()))

        root.mainloop()
        root.destroy()
        return self._result

    def _on_press(self, event: tk.Event) -> None:
        self._start = (event.x, event.y)
        if self._rect_id is not None:
            self._canvas.delete(self._rect_id)
            self._rect_id = None

    def _on_drag(self, event: tk.Event) -> None:
        if self._start is None:
            return
        if self._rect_id is not None:
            self._canvas.delete(self._rect_id)
        x0, y0 = self._start
        self._rect_id = self._canvas.create_rectangle(
            x0, y0, event.x, event.y,
            outline="#00ff00",
            width=2,
            dash=(4, 4),
        )

    def _on_release(self, event: tk.Event) -> None:
        if self._start is None:
            return
        x0, y0 = self._start
        x1, y1 = event.x, event.y
        if abs(x1 - x0) < 4 or abs(y1 - y0) < 4:
            return
        if self._rect_id is not None:
            self._canvas.delete(self._rect_id)
        self._rect_id = self._canvas.create_rectangle(
            x0, y0, x1, y1,
            outline="#00ff00",
            width=2,
        )

    def _current_display_rect(self) -> tuple[int, int, int, int] | None:
        if self._rect_id is None:
            return None
        coords = self._canvas.coords(self._rect_id)
        if len(coords) != 4:
            return None
        x0, y0, x1, y1 = coords
        left = int(min(x0, x1))
        top = int(min(y0, y1))
        width = int(abs(x1 - x0))
        height = int(abs(y1 - y0))
        if width < 4 or height < 4:
            return None
        return left, top, width, height

    def _to_original(self, rect: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        x, y, w, h = rect
        if self._scale != 1.0:
            x = int(x / self._scale)
            y = int(y / self._scale)
            w = int(w / self._scale)
            h = int(h / self._scale)
        return x, y, w, h

    def _confirm(self) -> None:
        rect = self._current_display_rect()
        if rect is None:
            return
        self._result = self._to_original(rect)
        self._canvas.winfo_toplevel().quit()

    def _reset(self) -> None:
        self._start = None
        if self._rect_id is not None:
            self._canvas.delete(self._rect_id)
            self._rect_id = None

    def _cancel(self) -> None:
        self._cancelled = True
        self._result = None
        self._canvas.winfo_toplevel().quit()
