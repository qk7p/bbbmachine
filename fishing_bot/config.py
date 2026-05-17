from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def as_mss_dict(self) -> dict[str, int]:
        return {
            "left": self.left,
            "top": self.top,
            "width": self.width,
            "height": self.height,
        }

    @classmethod
    def from_dict(cls, data: dict[str, int]) -> Rect:
        return cls(
            left=int(data["left"]),
            top=int(data["top"]),
            width=int(data["width"]),
            height=int(data["height"]),
        )


@dataclass
class BotConfig:
    monitor: int
    water: Rect
    slider: Rect
    raw: dict[str, Any]

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.raw.get(name, {}))


def load_config(path: Path | None = None) -> BotConfig:
    config_path = path or CONFIG_PATH
    if not config_path.is_file():
        raise FileNotFoundError(
            f"Config not found: {config_path}. Run: python calibrate.py"
        )

    with config_path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    return BotConfig(
        monitor=int(raw.get("monitor", 1)),
        water=Rect.from_dict(raw["water"]),
        slider=Rect.from_dict(raw["slider"]),
        raw=raw,
    )


def save_config(
    water: Rect,
    slider: Rect,
    path: Path | None = None,
    monitor: int = 1,
) -> None:
    config_path = path or CONFIG_PATH
    example_path = config_path.parent / "config.yaml.example"

    if example_path.is_file():
        with example_path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    else:
        data = {}

    data["monitor"] = monitor
    data["water"] = {
        "left": water.left,
        "top": water.top,
        "width": water.width,
        "height": water.height,
    }
    data["slider"] = {
        "left": slider.left,
        "top": slider.top,
        "width": slider.width,
        "height": slider.height,
    }

    with config_path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False)
