from __future__ import annotations

import logging
import random
import time
from typing import Any

from fishing_bot.click_backend import click, move_to

logger = logging.getLogger(__name__)


class Humanizer:
    def __init__(self, settings: dict[str, Any]) -> None:
        self._offset_min = int(settings.get("click_offset_min", -6))
        self._offset_max = int(settings.get("click_offset_max", 6))
        self._move_duration = tuple(settings.get("move_duration", [0.02, 0.06]))
        self._fish_pre = tuple(settings.get("fish_pre_click", [0.0, 0.03]))
        self._fish_post = tuple(settings.get("fish_post_click", [0.02, 0.05]))
        self._slider_pre = tuple(settings.get("slider_pre_click", [0.0, 0.0]))
        self._slider_post = tuple(settings.get("slider_post_click", [0.02, 0.04]))
        self._slider_move = tuple(settings.get("slider_move_duration", [0.0, 0.0]))
        self._slider_ox = tuple(settings.get("slider_offset_x", [-3, 3]))
        self._slider_oy = tuple(settings.get("slider_offset_y", [-2, 2]))
        self._post_round = tuple(settings.get("post_round_delay", [0.08, 0.18]))

    def jitter_point(self, x: int, y: int) -> tuple[int, int]:
        ox = random.randint(self._offset_min, self._offset_max)
        oy = random.randint(self._offset_min, self._offset_max)
        return x + ox, y + oy

    def click_at(self, x: int, y: int, *, target: str = "fish") -> None:
        if target == "slider":
            self.click_slider(x, y)
            return
        jx, jy = self.jitter_point(x, y)
        pre, post = self._fish_pre, self._fish_post
        delay = random.uniform(*pre)
        if delay > 0:
            time.sleep(delay)
        duration = random.uniform(*self._move_duration)
        logger.info("CLICK fish at (%d, %d)", jx, jy)
        try:
            click(jx, jy, duration=duration)
        except Exception:
            logger.exception("Fish click failed at (%d, %d)", jx, jy)
            raise
        post_delay = random.uniform(*post)
        if post_delay > 0:
            time.sleep(post_delay)

    def click_slider(self, x: int, y: int) -> None:
        jx = x + random.randint(self._slider_ox[0], self._slider_ox[1])
        jy = y + random.randint(self._slider_oy[0], self._slider_oy[1])
        delay = random.uniform(*self._slider_pre)
        if delay > 0:
            time.sleep(delay)
        duration = random.uniform(*self._slider_move)
        click(jx, jy, duration=duration)

    def post_round_pause(self) -> None:
        time.sleep(random.uniform(*self._post_round))
