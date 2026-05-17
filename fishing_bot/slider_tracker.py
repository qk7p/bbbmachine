"""Track horizontal slider movement and predict click position."""

from __future__ import annotations

from collections import deque


class SliderTracker:
    def __init__(self, *, max_samples: int = 10) -> None:
        self._samples: deque[tuple[float, float]] = deque(maxlen=max_samples)

    def reset(self) -> None:
        self._samples.clear()

    def add(self, t: float, screen_x: float) -> None:
        self._samples.append((t, screen_x))

    @property
    def count(self) -> int:
        return len(self._samples)

    @property
    def last_x(self) -> float | None:
        if not self._samples:
            return None
        return self._samples[-1][1]

    def velocity_x(self) -> float:
        if len(self._samples) < 2:
            return 0.0
        t0, x0 = self._samples[0]
        t1, x1 = self._samples[-1]
        dt = t1 - t0
        if dt <= 1e-6:
            return 0.0
        return (x1 - x0) / dt

    def predict_x(self, lead_seconds: float) -> float | None:
        x = self.last_x
        if x is None:
            return None
        return x + self.velocity_x() * lead_seconds

    @staticmethod
    def clamp_x(x: float, left: int, right: int) -> int:
        return int(max(left, min(right, round(x))))
