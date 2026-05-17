from __future__ import annotations

import random
import time
from typing import Any

import pyautogui


class Humanizer:
    def __init__(self, settings: dict[str, Any]) -> None:
        self._offset_min = int(settings.get("click_offset_min", -6))
        self._offset_max = int(settings.get("click_offset_max", 6))
        self._move_duration = tuple(settings.get("move_duration", [0.02, 0.06]))
        self._fish_pre = tuple(settings.get("fish_pre_click", [0.08, 0.20]))
        self._fish_post = tuple(settings.get("fish_post_click", [0.08, 0.25]))
        self._slider_pre = tuple(settings.get("slider_pre_click", [0.0, 0.0]))
        self._slider_post = tuple(settings.get("slider_post_click", [0.02, 0.05]))
        self._slider_move = tuple(settings.get("slider_move_duration", [0.0, 0.0]))
        self._slider_ox = tuple(settings.get("slider_offset_x", [-3, 3]))
        self._slider_oy = tuple(settings.get("slider_offset_y", [-2, 2]))
        self._post_round = tuple(settings.get("post_round_delay", [0.10, 0.30]))

    def jitter_point(self, x: int, y: int) -> tuple[int, int]:
        ox = random.randint(self._offset_min, self._offset_max)
        oy = random.randint(self._offset_min, self._offset_max)
        return x + ox, y + oy

    def click_at(self, x: int, y: int, *, target: str = "fish") -> None:
        if target == "slider":
            self.click_slider(x, y)
            return
        jx, jy = self.jitter_point(x, y)
        pre, post = self._delays_for(target)
        time.sleep(random.uniform(*pre))
        pyautogui.moveTo(
            jx,
            jy,
            duration=random.uniform(*self._move_duration),
        )
        pyautogui.click()
        time.sleep(random.uniform(*post))

    def click_slider(self, x: int, y: int) -> None:
        """Fast click with small offset — for a moving knob."""
        jx = x + random.randint(self._slider_ox[0], self._slider_ox[1])
        jy = y + random.randint(self._slider_oy[0], self._slider_oy[1])
        pre, post = self._slider_pre, self._slider_post
        delay = random.uniform(*pre)
        if delay > 0:
            time.sleep(delay)
        duration = random.uniform(*self._slider_move)
        pyautogui.moveTo(jx, jy, duration=duration)
        pyautogui.click()
        post_delay = random.uniform(*post)
        if post_delay > 0:
            time.sleep(post_delay)

    def post_round_pause(self) -> None:
        time.sleep(random.uniform(*self._post_round))

    def _delays_for(self, target: str) -> tuple[tuple[float, float], tuple[float, float]]:
        if target == "slider":
            return self._slider_pre, self._slider_post
        return self._fish_pre, self._fish_post
