"""Calibrate water and slider screen regions."""

from __future__ import annotations

import argparse
import sys
import time

try:
    import mss
except ModuleNotFoundError:
    print(
        "Не найден модуль 'mss'. Запускайте через venv:\n"
        "  .venv\\Scripts\\python.exe calibrate.py 2\n"
        "  .\\calibrate.ps1 2",
        file=sys.stderr,
    )
    raise SystemExit(1) from None

import numpy as np

from fishing_bot.config import CONFIG_PATH, Rect, save_config
from fishing_bot.monitor_util import get_monitor, list_monitors
from fishing_bot.roi_picker import RoiPicker


def _grab_full_screen(monitor_index: int = 1) -> np.ndarray:
    with mss.MSS() as sct:
        monitor = sct.monitors[monitor_index]
        shot = sct.grab(monitor)
        frame = np.array(shot, dtype=np.uint8)
        return frame[:, :, :3].copy()


def _countdown(seconds: int) -> None:
    if seconds <= 0:
        return
    print(f"\nПереключитесь на окно игры на нужном мониторе ({seconds} сек).")
    print("Терминал кликать не нужно — только мышь в окне калибровки.\n")
    for left in range(seconds, 0, -1):
        print(f"  Снимок через {left}...")
        time.sleep(1)


def _pick_roi(
    frame: np.ndarray,
    title: str,
    monitor: dict[str, int],
) -> Rect | None:
    print(f"\n{title}")
    print("  Выделите область мышью → кнопка «Подтвердить» (клавиатуру можно не трогать).")
    picker = RoiPicker(frame, title, monitor=monitor)
    rect = picker.run()
    if rect is None:
        return None
    x, y, w, h = rect
    return Rect(left=x, top=y, width=w, height=h)


def main() -> int:
    parser = argparse.ArgumentParser(description="Calibrate fishing bot screen regions")
    parser.add_argument(
        "monitor",
        nargs="?",
        type=int,
        default=1,
        help="Monitor index for mss (1=primary, 2=second, ...). Default: 1",
    )
    parser.add_argument(
        "--delay",
        type=int,
        default=5,
        metavar="SEC",
        help="Seconds before screenshot (time to focus game). Default: 5",
    )
    parser.add_argument(
        "--list-monitors",
        action="store_true",
        help="Print monitor list and exit",
    )
    args = parser.parse_args()

    if args.list_monitors:
        print("Monitors (mss index):")
        list_monitors()
        return 0

    monitor_index = args.monitor
    try:
        mon = get_monitor(monitor_index)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        print("Список: python calibrate.py --list-monitors", file=sys.stderr)
        return 1

    print("Калибровка Farm RPG")
    print(f"  Монитор [{monitor_index}]: {mon['width']}x{mon['height']} at ({mon['left']}, {mon['top']})")
    print("  Области: 1) голубая вода  2) полоса ползунка")
    print()
    print("Совет: игра на 2-м мониторе →  .venv\\Scripts\\python.exe calibrate.py 2")

    _countdown(args.delay)

    try:
        frame = _grab_full_screen(monitor_index)
    except Exception as exc:
        print(f"Ошибка захвата экрана: {exc}", file=sys.stderr)
        return 1

    water = _pick_roi(frame, "1/2 — Зона воды", mon)
    if water is None:
        print("Отменено.")
        return 1

    slider = _pick_roi(frame, "2/2 — Зона ползунка", mon)
    if slider is None:
        print("Отменено.")
        return 1

    save_config(water, slider, path=CONFIG_PATH, monitor=monitor_index)

    print(f"\nСохранено: {CONFIG_PATH}")
    print(f"  water:   left={water.left} top={water.top} {water.width}x{water.height}")
    print(f"  slider:  left={slider.left} top={slider.top} {slider.width}x{slider.height}")
    print(f"  monitor: {monitor_index}")
    print("\nБот:  .venv\\Scripts\\python.exe main.py --debug")
    print("      F8 старт/стоп — работает в игре, терминал не нужен")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nОтменено.")
        raise SystemExit(1)
