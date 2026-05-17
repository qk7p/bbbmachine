from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np


@dataclass(frozen=True)
class SliderDetection:
    local_x: int
    local_y: int
    area: float


@dataclass(frozen=True)
class SliderFrameStats:
    blue_pixels: int
    best_area: float


class SliderDetector:
    def __init__(self, settings: dict[str, Any]) -> None:
        self._lower = np.array(
            [
                int(settings.get("slider_h_min", 85)),
                int(settings.get("slider_s_min", 60)),
                int(settings.get("slider_v_min", 80)),
            ],
            dtype=np.uint8,
        )
        self._upper = np.array(
            [
                int(settings.get("slider_h_max", 145)),
                int(settings.get("slider_s_max", 255)),
                int(settings.get("slider_v_max", 255)),
            ],
            dtype=np.uint8,
        )
        self._min_area = float(settings.get("min_slider_area", 40))
        self._b_min = int(settings.get("slider_b_min", 120))
        self._hough_min_radius = int(settings.get("slider_hough_min_radius", 6))
        self._hough_max_radius = int(settings.get("slider_hough_max_radius", 45))

    def frame_stats(self, frame_bgr: np.ndarray) -> SliderFrameStats:
        mask = self._combined_mask(frame_bgr)
        return SliderFrameStats(
            blue_pixels=int(cv2.countNonZero(mask)),
            best_area=self._max_contour_area(mask),
        )

    def detect(self, frame_bgr: np.ndarray) -> SliderDetection | None:
        mask = self._combined_mask(frame_bgr)
        hit = self._best_from_mask(mask)
        if hit is not None:
            return hit
        return self._detect_hough(mask)

    def debug_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        """BGR visualization: white = detected blue."""
        mask = self._combined_mask(frame_bgr)
        vis = frame_bgr.copy()
        vis[mask > 0] = (0, 255, 255)
        return vis

    def _combined_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        hsv_mask = self._hsv_mask(frame_bgr)
        bgr_mask = self._bgr_blue_mask(frame_bgr)
        combined = cv2.bitwise_or(hsv_mask, bgr_mask)
        combined = cv2.morphologyEx(combined, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        return combined

    def _hsv_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        return cv2.inRange(hsv, self._lower, self._upper)

    def _bgr_blue_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        b, g, r = cv2.split(frame_bgr)
        b_i = b.astype(np.int16)
        g_i = g.astype(np.int16)
        r_i = r.astype(np.int16)
        mask = (
            (b_i >= self._b_min)
            & (b_i > g_i + 25)
            & (b_i > r_i + 35)
            & (b_i > 90)
        )
        return np.where(mask, 255, 0).astype(np.uint8)

    def _best_from_mask(self, mask: np.ndarray) -> SliderDetection | None:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best = None
        best_score = 0.0
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < self._min_area:
                continue
            x, y, w, h = cv2.boundingRect(contour)
            aspect = w / max(h, 1)
            if aspect > 3.5 or aspect < 0.25:
                continue
            score = area
            if score <= best_score:
                continue
            best_score = score
            cx = x + w // 2
            cy = y + h // 2
            best = SliderDetection(local_x=cx, local_y=cy, area=area)
        return best

    def _detect_hough(self, mask: np.ndarray) -> SliderDetection | None:
        if cv2.countNonZero(mask) < self._min_area:
            return None
        blurred = cv2.GaussianBlur(mask, (5, 5), 1)
        circles = cv2.HoughCircles(
            blurred,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=30,
            param1=50,
            param2=10,
            minRadius=self._hough_min_radius,
            maxRadius=self._hough_max_radius,
        )
        if circles is None:
            return None
        circles = np.uint16(np.around(circles))
        x, y, r = circles[0][0]
        area = float(np.pi * r * r)
        if area < self._min_area:
            return None
        return SliderDetection(local_x=int(x), local_y=int(y), area=area)

    @staticmethod
    def _max_contour_area(mask: np.ndarray) -> float:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return 0.0
        return float(max(cv2.contourArea(c) for c in contours))
