from __future__ import annotations

from pathlib import Path

import cv2
import pytest
import yaml

from fishing_bot.detect_fish import FishDetector
from fishing_bot.detect_slider import SliderDetector

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
EXAMPLE_CONFIG = Path(__file__).resolve().parent.parent / "config.yaml.example"


@pytest.fixture
def detection_settings() -> dict:
    with EXAMPLE_CONFIG.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    settings = dict(data["detection"])
    settings["confirm_frames"] = 1
    settings["motion_thresh"] = 12
    return settings


def test_detect_fish_on_fixture(detection_settings: dict) -> None:
    path = FIXTURES / "fish_water.png"
    assert path.is_file(), f"Missing fixture: {path}"

    frame = cv2.imread(str(path))
    assert frame is not None

    detector = FishDetector(detection_settings)
    assert not detector.is_catch_screen(frame)

    detection_settings["min_fish_area"] = 280
    detection_settings["confirm_frames"] = 1
    detector = FishDetector(detection_settings)
    h, _w = frame.shape[:2]
    crop = frame[: int(h * 0.82), :]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    detector._prev_gray = (gray.astype("int16") - 25).clip(0, 255).astype("uint8")
    analysis = detector.analyze(crop)
    assert analysis.flash is not None, "Fish flash should be detected"
    hit = detector.confirm_flash(analysis.flash)
    assert hit is not None
    h, w = crop.shape[:2]
    assert w * 0.35 < hit.local_x < w * 0.85
    assert h * 0.15 < hit.local_y < h * 0.95
    assert hit.area >= detection_settings["min_fish_area"]


def test_detect_slider_on_fixture(detection_settings: dict) -> None:
    path = FIXTURES / "full_with_slider.png"
    assert path.is_file(), f"Missing fixture: {path}"

    frame = cv2.imread(str(path))
    assert frame is not None

    h, w = frame.shape[:2]
    # Bottom band where the slider track lives (below action buttons).
    y0 = int(h * 0.88)
    slider_crop = frame[y0:h, int(w * 0.25) : int(w * 0.75)]

    detection_settings = dict(detection_settings)
    detection_settings.setdefault("slider_b_min", 120)
    detection_settings.setdefault("min_slider_area", 40)

    detector = SliderDetector(detection_settings)
    hit = detector.detect(slider_crop)
    assert hit is not None, "Blue slider knob should be detected"
    assert hit.area >= detection_settings["min_slider_area"]
