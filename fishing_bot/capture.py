from __future__ import annotations

import numpy as np
import mss
import cv2

from fishing_bot.config import BotConfig, Rect


class ScreenCapture:
    def __init__(self, config: BotConfig) -> None:
        self._config = config
        self._sct = mss.MSS()

    def grab_rect(self, rect: Rect) -> np.ndarray:
        monitor = self._sct.monitors[self._config.monitor]
        region = {
            "left": monitor["left"] + rect.left,
            "top": monitor["top"] + rect.top,
            "width": rect.width,
            "height": rect.height,
        }
        shot = self._sct.grab(region)
        frame = np.array(shot, dtype=np.uint8)
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

    def grab_water(self) -> np.ndarray:
        return self.grab_rect(self._config.water)

    def grab_slider(self) -> np.ndarray:
        return self.grab_rect(self._config.slider)

    def to_screen_point(self, rect: Rect, local_x: int, local_y: int) -> tuple[int, int]:
        monitor = self._sct.monitors[self._config.monitor]
        screen_x = monitor["left"] + rect.left + local_x
        screen_y = monitor["top"] + rect.top + local_y
        return screen_x, screen_y

    def slider_screen_x_bounds(self) -> tuple[int, int]:
        monitor = self._sct.monitors[self._config.monitor]
        left = monitor["left"] + self._config.slider.left
        return left, left + self._config.slider.width

    def close(self) -> None:
        self._sct.close()
