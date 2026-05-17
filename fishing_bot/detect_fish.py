from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np


@dataclass(frozen=True)
class FishDetection:
    local_x: int
    local_y: int
    area: float


@dataclass(frozen=True)
class FrameStats:
    v_mean: float
    best_dark_area: float
    best_motion_area: float
    bad_capture: bool
    catch_screen: bool


class FishDetector:
    def __init__(self, settings: dict[str, Any]) -> None:
        self._v_max = int(settings.get("fish_v_max", 65))
        self._s_max = int(settings.get("fish_s_max", 120))
        self._min_area = float(settings.get("min_fish_area", 350))
        self._confirm_frames = int(settings.get("confirm_frames", 1))
        self._catch_v_mean = float(settings.get("catch_screen_v_mean", 75))
        self._motion_thresh = int(settings.get("motion_thresh", 16))
        self._bg_alpha = float(settings.get("bg_alpha", 0.12))
        self._streak = 0
        self._bg: np.ndarray | None = None

    def reset(self) -> None:
        self._streak = 0
        self._bg = None

    def frame_stats(self, frame_bgr: np.ndarray) -> FrameStats:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        v_mean = float(np.mean(hsv[:, :, 2]))
        bad = v_mean < 35.0
        catch = (not bad) and self._is_catch_layout(frame_bgr, hsv)
        dark = self._dark_mask(frame_bgr)
        motion = self._motion_mask(frame_bgr)
        combined = cv2.bitwise_and(dark, motion)
        best_dark = self._max_contour_area(dark)
        best_motion = self._max_contour_area(combined)
        return FrameStats(
            v_mean=v_mean,
            best_dark_area=best_dark,
            best_motion_area=best_motion,
            bad_capture=bad,
            catch_screen=catch,
        )

    def is_catch_screen(self, frame_bgr: np.ndarray) -> bool:
        stats = self.frame_stats(frame_bgr)
        return stats.catch_screen

    def detect_candidate(self, frame_bgr: np.ndarray) -> FishDetection | None:
        stats = self.frame_stats(frame_bgr)
        if stats.bad_capture or stats.catch_screen:
            return None
        return self._find_fish_blob(frame_bgr)

    def detect(self, frame_bgr: np.ndarray) -> FishDetection | None:
        stats = self.frame_stats(frame_bgr)
        if stats.bad_capture or stats.catch_screen:
            self._streak = 0
            return None

        best = self._find_fish_blob(frame_bgr)
        if best is None:
            self._streak = 0
            return None

        self._streak += 1
        if self._streak < self._confirm_frames:
            return None
        return best

    def _is_catch_layout(self, frame_bgr: np.ndarray, hsv: np.ndarray) -> bool:
        """Catch UI darkens the upper part; ignore fully black captures."""
        h = frame_bgr.shape[0]
        top_v = float(np.mean(hsv[: max(1, h // 3), :, 2]))
        return top_v < self._catch_v_mean

    def _update_background(self, gray: np.ndarray) -> None:
        g = gray.astype(np.float32)
        if self._bg is None:
            self._bg = g.copy()
            return
        cv2.accumulateWeighted(g, self._bg, self._bg_alpha)

    def _motion_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        self._update_background(gray)
        if self._bg is None:
            return np.zeros_like(gray)
        bg_u8 = cv2.convertScaleAbs(self._bg)
        diff = cv2.absdiff(gray, bg_u8)
        _, mask = cv2.threshold(diff, self._motion_thresh, 255, cv2.THRESH_BINARY)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        return mask

    def _dark_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        dark = hsv[:, :, 2] < self._v_max
        low_sat = hsv[:, :, 1] < self._s_max
        mask = np.where(dark & low_sat, 255, 0).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        return mask

    def _find_fish_blob(self, frame_bgr: np.ndarray) -> FishDetection | None:
        dark = self._dark_mask(frame_bgr)
        motion = self._motion_mask(frame_bgr)
        combined = cv2.bitwise_and(dark, motion)

        hit = self._best_contour(combined)
        if hit is not None:
            return hit
        return self._best_contour(dark)

    def _best_contour(self, mask: np.ndarray) -> FishDetection | None:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best = None
        best_area = 0.0
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < self._min_area or area <= best_area:
                continue
            moments = cv2.moments(contour)
            if moments["m00"] == 0:
                continue
            cx = int(moments["m10"] / moments["m00"])
            cy = int(moments["m01"] / moments["m00"])
            best_area = area
            best = FishDetection(local_x=cx, local_y=cy, area=area)
        return best

    @staticmethod
    def _max_contour_area(mask: np.ndarray) -> float:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return 0.0
        return float(max(cv2.contourArea(c) for c in contours))
