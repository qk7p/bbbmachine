"""Print capture/detection stats for the water ROI (run while fishing)."""

from __future__ import annotations

import sys
import time

import cv2

from fishing_bot.capture import ScreenCapture
from fishing_bot.config import load_config
from fishing_bot.detect_fish import FishDetector
from fishing_bot.detect_slider import SliderDetector


def main() -> int:
    try:
        config = load_config()
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1

    cap = ScreenCapture(config)
    fish = FishDetector(config.section("detection"))
    slider = SliderDetector(config.section("detection"))

    print("Диагностика 15 сек — держите активную рыбалку на экране...")
    print("v_mean: яркость воды (>80 норма, <35 чёрный захват mss)")
    print("motion/dark: площадь лучшего пятна (нужно >= min_fish_area)\n")

    t_end = time.monotonic() + 15.0
    n = 0
    while time.monotonic() < t_end:
        water = cap.grab_water()
        stats = fish.frame_stats(water)
        cand = fish.detect_candidate(water)
        n += 1

        if n % 10 == 0:
            s_frame = cap.grab_slider()
            s_hit = slider.detect(s_frame)
            print(
                f"v={stats.v_mean:5.1f} dark={stats.best_dark_area:6.0f} "
                f"motion={stats.best_motion_area:6.0f} "
                f"bad={stats.bad_capture} catch={stats.catch_screen} "
                f"cand={'yes' if cand else 'no ':3} "
                f"slider={'yes' if s_hit else 'no'}"
            )

        time.sleep(0.05)

    out = "debug_water.png"
    cv2.imwrite(out, water)
    print(f"\nПоследний кадр воды: {out}")
    if stats.bad_capture:
        print(
            "ВНИМАНИЕ: захват почти чёрный. В Chrome: отключите аппаратное ускорение\n"
            "или сделайте окно не полноэкранным — иначе mss не видит игру."
        )
    cap.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
