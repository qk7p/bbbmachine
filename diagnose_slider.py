"""Save slider ROI + detection mask (run right after clicking a fish)."""

from __future__ import annotations

import sys
import time

import cv2

from fishing_bot.capture import ScreenCapture
from fishing_bot.config import load_config
from fishing_bot.detect_slider import SliderDetector


def main() -> int:
    try:
        config = load_config()
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1

    cap = ScreenCapture(config)
    det = SliderDetector(config.section("detection"))

    print("10 сек — кликните рыбу, ждите ползунок...")
    t_end = time.monotonic() + 10.0
    best_area = 0.0
    last_frame = None

    while time.monotonic() < t_end:
        frame = cap.grab_slider()
        last_frame = frame
        stats = det.frame_stats(frame)
        hit = det.detect(frame)
        if stats.best_area > best_area:
            best_area = stats.best_area
        if hit:
            print(f"FOUND @ ({hit.local_x}, {hit.local_y}) area={hit.area:.0f}")
        elif int(time.monotonic() * 2) % 2 == 0:
            print(f"blue_px={stats.blue_pixels} best_area={stats.best_area:.0f}")
        time.sleep(0.02)

    if last_frame is not None:
        cv2.imwrite("debug_slider.png", last_frame)
        cv2.imwrite("debug_slider_mask.png", det.debug_mask(last_frame))
        print("Saved debug_slider.png, debug_slider_mask.png (yellow = detected blue)")

    cap.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
