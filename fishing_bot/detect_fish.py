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


@dataclass(frozen=True)
class FishFrameAnalysis:
    stats: FrameStats
    flash: FishDetection | None
    dark: FishDetection | None


class FishDetector:
    def __init__(self, settings: dict[str, Any]) -> None:
        self._v_max = int(settings.get("fish_v_max", 65))
        self._s_max = int(settings.get("fish_s_max", 120))
        self._v_max_bottom = int(settings.get("fish_bottom_v_max", 82))
        self._s_max_bottom = int(settings.get("fish_bottom_s_max", 140))
        self._bottom_start = float(settings.get("fish_bottom_start_frac", 0.45))
        self._edge_exclude = float(settings.get("fish_edge_exclude_frac", 0.07))
        self._min_area = float(settings.get("min_fish_area", 400))
        self._min_area_bottom = float(settings.get("min_fish_area_bottom", 320))
        self._max_area_frac = float(settings.get("max_fish_area_frac", 0.08))
        self._motion_thresh = int(settings.get("motion_thresh", 18))
        self._confirm_frames = int(settings.get("confirm_frames", 1))
        self._catch_v_mean = float(settings.get("catch_screen_v_mean", 75))
        self._streak = 0
        self._prev_gray: np.ndarray | None = None

    def reset(self) -> None:
        self._streak = 0
        self._prev_gray = None

    def analyze(self, frame_bgr: np.ndarray) -> FishFrameAnalysis:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        v_mean = float(np.mean(hsv[:, :, 2]))
        bad = v_mean < 35.0
        catch = (not bad) and self._is_catch_layout(frame_bgr, hsv)
        stats = FrameStats(
            v_mean=v_mean,
            best_dark_area=0.0,
            best_motion_area=0.0,
            bad_capture=bad,
            catch_screen=catch,
        )
        if bad or catch:
            return FishFrameAnalysis(stats=stats, flash=None, dark=None)

        h, w = frame_bgr.shape[:2]
        max_area = w * h * self._max_area_frac
        dark_mask = self._dark_mask(frame_bgr)
        motion_mask = self._instant_motion_mask(frame_bgr, update_prev=True)
        flash_mask = cv2.bitwise_and(dark_mask, motion_mask)

        stats = FrameStats(
            v_mean=v_mean,
            best_dark_area=self._max_contour_area(dark_mask),
            best_motion_area=self._max_contour_area(flash_mask),
            bad_capture=False,
            catch_screen=False,
        )

        flash = self._best_from_masks(
            flash_mask, max_area, w, h, (self._min_area, self._min_area_bottom)
        )
        dark = self._best_from_masks(
            dark_mask, max_area, w, h, (self._min_area, self._min_area_bottom)
        )
        return FishFrameAnalysis(stats=stats, flash=flash, dark=dark)

    def frame_stats(self, frame_bgr: np.ndarray) -> FrameStats:
        return self.analyze(frame_bgr).stats

    def is_catch_screen(self, frame_bgr: np.ndarray) -> bool:
        return self.analyze(frame_bgr).stats.catch_screen

    def confirm_flash(self, flash: FishDetection | None) -> FishDetection | None:
        """Apply confirm_frames streak to a flash detection (single frame analyze)."""
        if flash is None:
            self._streak = 0
            return None
        self._streak += 1
        if self._streak < self._confirm_frames:
            return None
        return flash

    def detect(self, frame_bgr: np.ndarray) -> FishDetection | None:
        analysis = self.analyze(frame_bgr)
        if analysis.stats.bad_capture or analysis.stats.catch_screen:
            self._streak = 0
            return None
        return self.confirm_flash(analysis.flash)

    def _is_catch_layout(self, frame_bgr: np.ndarray, hsv: np.ndarray) -> bool:
        h = frame_bgr.shape[0]
        top_v = float(np.mean(hsv[: max(1, h // 3), :, 2]))
        return top_v < self._catch_v_mean

    def _apply_edge_mask(self, mask: np.ndarray) -> np.ndarray:
        h, w = mask.shape[:2]
        out = mask.copy()
        cut_b = int(h * (1.0 - self._edge_exclude))
        cut_t = int(h * self._edge_exclude * 0.5)
        if cut_b < h:
            out[cut_b:, :] = 0
        if cut_t > 0:
            out[:cut_t, :] = 0
        return out

    def _instant_motion_mask(
        self, frame_bgr: np.ndarray, *, update_prev: bool
    ) -> np.ndarray:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        if self._prev_gray is None or self._prev_gray.shape != gray.shape:
            if update_prev:
                self._prev_gray = gray.copy()
            return np.zeros_like(gray)

        diff = cv2.absdiff(gray, self._prev_gray)
        if update_prev:
            self._prev_gray = gray.copy()

        _, mask = cv2.threshold(diff, self._motion_thresh, 255, cv2.THRESH_BINARY)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        return self._apply_edge_mask(mask)

    def _dark_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        h = frame_bgr.shape[0]
        split = int(h * self._bottom_start)

        dark = (hsv[:, :, 2] < self._v_max) & (hsv[:, :, 1] < self._s_max)
        mask = np.where(dark, 255, 0).astype(np.uint8)

        if split < h:
            dark_b = (hsv[split:, :, 2] < self._v_max_bottom) & (
                hsv[split:, :, 1] < self._s_max_bottom
            )
            mask[split:, :] = np.where(dark_b, 255, 0).astype(np.uint8)

        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        return self._apply_edge_mask(mask)

    def _best_from_masks(
        self,
        mask: np.ndarray,
        max_area: float,
        frame_w: int,
        frame_h: int,
        min_areas: tuple[float, float],
    ) -> FishDetection | None:
        hits: list[FishDetection] = []
        for min_a in min_areas:
            hit = self._best_contour(mask, min_a, max_area, frame_w, frame_h)
            if hit is not None:
                hits.append(hit)
        if not hits:
            return None
        return max(hits, key=lambda d: d.area)

    def _best_contour(
        self,
        mask: np.ndarray,
        min_area: float,
        max_area: float,
        frame_w: int,
        frame_h: int,
    ) -> FishDetection | None:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best = None
        best_area = 0.0
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < min_area or area > max_area or area <= best_area:
                continue
            x, y, bw, bh = cv2.boundingRect(contour)
            if bw > frame_w * 0.45:
                if bh < frame_h * 0.12 or bh > frame_h * 0.55:
                    continue
            elif bh > frame_h * 0.55:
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
