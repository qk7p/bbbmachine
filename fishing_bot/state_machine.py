from __future__ import annotations

import enum
import logging
import time
from typing import Callable

from fishing_bot.capture import ScreenCapture
from fishing_bot.config import BotConfig
from fishing_bot.detect_fish import FishDetector
from fishing_bot.detect_slider import SliderDetector
from fishing_bot.debug_overlay import DebugOverlay
from fishing_bot.humanize import Humanizer
from fishing_bot.slider_tracker import SliderTracker

logger = logging.getLogger(__name__)


class Phase(enum.Enum):
    IDLE = "idle"
    HUNT_FISH = "hunt_fish"
    HUNT_SLIDER = "hunt_slider"


class FishingBot:
    def __init__(
        self,
        config: BotConfig,
        *,
        should_run: Callable[[], bool] | None = None,
        is_paused: Callable[[], bool] | None = None,
        debug_overlay: DebugOverlay | None = None,
    ) -> None:
        self._config = config
        self._should_run = should_run or (lambda: True)
        self._is_paused = is_paused or (lambda: False)

        detection = config.section("detection")
        timing = config.section("timing")
        humanize_cfg = config.section("humanize")

        self._capture = ScreenCapture(config)
        self._fish = FishDetector(detection)
        self._slider = SliderDetector(detection)
        self._human = Humanizer(humanize_cfg)

        self._slider_timeout = float(timing.get("slider_timeout", 2.0))
        self._slider_appear_delay = float(timing.get("slider_appear_delay", 0.5))
        self._slider_lead_time = float(timing.get("slider_lead_time", 0.08))
        self._slider_track_frames = int(timing.get("slider_track_frames", 2))
        self._slider_retry_interval = float(timing.get("slider_retry_interval", 0.04))
        self._slider_max_clicks = int(timing.get("slider_max_clicks", 14))
        spreads = timing.get("slider_spread_px", [-40, -20, 0, 20, 40])
        self._slider_spread_px: list[int] = [int(x) for x in spreads]
        self._catch_pause = float(timing.get("catch_pause", 0.5))
        self._fish_interval = float(timing.get("hunt_fish_interval", 0.01))
        self._overlay = debug_overlay

        self.phase = Phase.IDLE
        self._slider_deadline: float | None = None
        self._slider_wait_until: float = 0.0
        self._slider_tracker = SliderTracker()
        self._slider_clicks_done = 0
        self._slider_next_click_at: float = 0.0
        self._slider_gone_frames = 0
        self._catch_until: float = 0.0
        self._fish_click_cooldown_until: float = 0.0
        self._verbose = False
        self._last_diag_log: float = 0.0
        self._last_slider_diag_log: float = 0.0
        self._warned_bad_capture = False

    def set_verbose(self, enabled: bool) -> None:
        self._verbose = enabled

    def run_forever(self) -> None:
        logger.info("Bot ready. F8=start/stop, F9=pause, Esc=quit")
        while self._should_run():
            if self._is_paused():
                time.sleep(0.05)
                continue

            if self.phase == Phase.IDLE:
                time.sleep(0.05)
                continue

            if self.phase == Phase.HUNT_FISH:
                self._tick_hunt_fish()
            elif self.phase == Phase.HUNT_SLIDER:
                self._tick_hunt_slider()

        self._capture.close()
        if self._overlay is not None:
            self._overlay.stop()

    def start(self) -> None:
        self.phase = Phase.HUNT_FISH
        self._fish.reset()
        self._slider_deadline = None
        self._slider_wait_until = 0.0
        logger.info("Started — hunting fish")
        self._sync_overlay(phase=Phase.HUNT_FISH.value, status="started")

    def stop(self) -> None:
        self.phase = Phase.IDLE
        self._slider_deadline = None
        self._slider_wait_until = 0.0
        logger.info("Stopped")
        self._sync_overlay(
            phase=Phase.IDLE.value,
            fish_screen=None,
            fish_candidate_screen=None,
            slider_screen=None,
            catch_screen=False,
            status="stopped",
        )

    def toggle(self) -> None:
        if self.phase == Phase.IDLE:
            self.start()
        else:
            self.stop()

    def _sync_overlay(self, **kwargs: object) -> None:
        if self._overlay is not None:
            self._overlay.push(**kwargs)

    def _tick_hunt_fish(self) -> None:
        now = time.monotonic()
        if now < self._catch_until:
            self._sync_overlay(phase=Phase.HUNT_FISH.value, status="catch pause")
            time.sleep(0.05)
            return

        frame = self._capture.grab_water()
        # Single analyze() per frame — frame_stats() also calls analyze and would break motion.
        analysis = self._fish.analyze(frame)
        stats = analysis.stats
        flash = analysis.flash
        dark = analysis.dark

        if stats.bad_capture:
            if not self._warned_bad_capture:
                logger.warning(
                    "Water capture very dark (v=%.1f). Browser may block screenshots — "
                    "try windowed mode or disable GPU acceleration in Chrome.",
                    stats.v_mean,
                )
                self._warned_bad_capture = True
            self._sync_overlay(phase=Phase.HUNT_FISH.value, status="bad capture")
            time.sleep(0.1)
            return

        if self._verbose and now - self._last_diag_log > 2.0:
            self._last_diag_log = now
            logger.info(
                "scan v=%.0f dark=%.0f motion=%.0f catch=%s",
                stats.v_mean,
                stats.best_dark_area,
                stats.best_motion_area,
                stats.catch_screen,
            )

        if stats.catch_screen:
            self._catch_until = now + self._catch_pause
            self._fish.reset()
            self._sync_overlay(
                phase=Phase.HUNT_FISH.value,
                catch_screen=True,
                fish_screen=None,
                fish_candidate_screen=None,
                status="catch screen",
            )
            time.sleep(0.05)
            return

        if now < self._fish_click_cooldown_until:
            time.sleep(self._fish_interval)
            return

        click_target = flash or dark
        hit = self._fish.confirm_flash(click_target) if click_target else None

        fish_screen = None
        cand_screen = None
        if click_target is not None:
            pt = self._capture.to_screen_point(
                self._config.water, click_target.local_x, click_target.local_y
            )
            if hit is not None:
                fish_screen = pt
            else:
                cand_screen = pt

        status = "scanning"
        if hit is not None:
            status = "fish → click"
        elif flash is not None:
            status = "fish flash"
        elif dark is not None:
            status = "fish seen"

        self._sync_overlay(
            phase=Phase.HUNT_FISH.value,
            catch_screen=False,
            fish_screen=fish_screen,
            fish_candidate_screen=cand_screen,
            slider_screen=None,
            status=status,
        )

        if hit is None:
            time.sleep(self._fish_interval)
            return

        assert fish_screen is not None
        sx, sy = fish_screen
        logger.info("Fish @ (%d, %d) area=%.0f", sx, sy, hit.area)
        if self._overlay is not None:
            self._overlay.mark_click(sx, sy, "fish click")
        self._human.click_at(sx, sy, target="fish")
        self._fish.reset()
        self._fish_click_cooldown_until = time.monotonic() + 0.2

        now = time.monotonic()
        self.phase = Phase.HUNT_SLIDER
        self._slider_tracker.reset()
        self._slider_clicks_done = 0
        self._slider_gone_frames = 0
        self._slider_next_click_at = 0.0
        self._slider_wait_until = now + self._slider_appear_delay
        self._slider_deadline = self._slider_wait_until + self._slider_timeout
        self._last_slider_diag_log = 0.0
        self._sync_overlay(phase=Phase.HUNT_SLIDER.value, status="slider wait")
        logger.info(
            "Waiting %.2fs for slider, then up to %d clicks (%.1fs)",
            self._slider_appear_delay,
            self._slider_max_clicks,
            self._slider_timeout,
        )

    def _tick_hunt_slider(self) -> None:
        now = time.monotonic()
        if now < self._slider_wait_until:
            self._sync_overlay(phase=Phase.HUNT_SLIDER.value, status="slider wait")
            time.sleep(0.02)
            return

        if self._slider_deadline is not None and now > self._slider_deadline:
            logger.warning("Slider timeout — back to fish")
            self._sync_overlay(status="slider timeout")
            self._enter_hunt_fish()
            return

        frame = self._capture.grab_slider()
        s_stats = self._slider.frame_stats(frame)

        if self._verbose and now - self._last_slider_diag_log > 0.4:
            self._last_slider_diag_log = now
            logger.info(
                "slider scan blue_px=%d area=%.0f",
                s_stats.blue_pixels,
                s_stats.best_area,
            )

        hit = self._slider.detect(frame)
        slider_screen = None
        if hit is not None:
            self._slider_gone_frames = 0
            slider_screen = self._capture.to_screen_point(
                self._config.slider, hit.local_x, hit.local_y
            )
            self._slider_tracker.add(now, float(slider_screen[0]))
        elif self._slider_clicks_done > 0:
            self._slider_gone_frames += 1
            if self._slider_gone_frames >= 6:
                logger.info("Slider gone after %d clicks — next fish", self._slider_clicks_done)
                self._human.post_round_pause()
                self._enter_hunt_fish()
                return

        status = "waiting slider"
        if hit is not None:
            vx = self._slider_tracker.velocity_x()
            status = f"track n={self._slider_tracker.count} vx={vx:.0f}px/s"

        self._sync_overlay(
            phase=Phase.HUNT_SLIDER.value,
            fish_screen=None,
            fish_candidate_screen=None,
            slider_screen=slider_screen,
            status=status,
        )

        if hit is None or slider_screen is None:
            return

        if self._slider_tracker.count < self._slider_track_frames:
            return

        if now < self._slider_next_click_at:
            return

        if self._slider_clicks_done >= self._slider_max_clicks:
            logger.warning("Slider max clicks (%d) — back to fish", self._slider_max_clicks)
            self._human.post_round_pause()
            self._enter_hunt_fish()
            return

        sx, sy = slider_screen
        sl, sr = self._capture.slider_screen_x_bounds()
        lead = self._slider_lead_time
        predicted = self._slider_tracker.predict_x(lead)
        base_x = predicted if predicted is not None else float(sx)
        spread = self._slider_spread_px[
            self._slider_clicks_done % len(self._slider_spread_px)
        ]
        sx = SliderTracker.clamp_x(base_x + spread, sl, sr)

        vx = self._slider_tracker.velocity_x()
        logger.info(
            "Slider click #%d @ (%d, %d) spread=%+d lead=%.0fms vx=%.0f",
            self._slider_clicks_done + 1,
            sx,
            sy,
            spread,
            lead * 1000,
            vx,
        )
        if self._overlay is not None:
            self._overlay.mark_click(sx, sy, "slider")
        self._human.click_slider(sx, sy)
        self._slider_clicks_done += 1
        self._slider_next_click_at = now + self._slider_retry_interval

    def _enter_hunt_fish(self) -> None:
        self.phase = Phase.HUNT_FISH
        self._fish.reset()
        self._slider_deadline = None
        self._slider_wait_until = 0.0
        self._slider_tracker.reset()
        self._slider_clicks_done = 0
        self._slider_gone_frames = 0
