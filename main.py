"""Farm RPG fishing bot — entry point."""

from __future__ import annotations

import argparse
import logging
import sys

import pyautogui

from fishing_bot.config import load_config
from fishing_bot.debug_overlay import DebugOverlay
from fishing_bot.state_machine import FishingBot

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0


def _setup_hotkeys(
    *,
    bot: FishingBot,
    overlay: DebugOverlay | None,
    running: list[bool],
    paused: list[bool],
) -> object:
    """Return hotkey backend with .start() and .stop()."""

    if sys.platform == "win32":
        from fishing_bot.hotkeys_win import (
            HOTKEY_ESC,
            HOTKEY_F7,
            HOTKEY_F8,
            HOTKEY_F9,
            GlobalHotkeys,
        )

        hk = GlobalHotkeys()

        def stop_all() -> None:
            running[0] = False
            bot.stop()

        hk.bind(HOTKEY_F8, bot.toggle)
        hk.bind(HOTKEY_F9, lambda: _toggle_pause(paused))
        if overlay is not None:
            hk.bind(HOTKEY_F7, lambda: _toggle_overlay(overlay))
        hk.bind(HOTKEY_ESC, stop_all)
        hk.start()
        return hk

    from pynput import keyboard

    def on_press(key: keyboard.Key | keyboard.KeyCode | None) -> None:
        if key == keyboard.Key.esc:
            running[0] = False
            bot.stop()
            return False
        if key == keyboard.Key.f8:
            bot.toggle()
        if key == keyboard.Key.f9:
            _toggle_pause(paused)
        if key == keyboard.Key.f7 and overlay is not None:
            _toggle_overlay(overlay)

    listener = keyboard.Listener(on_press=on_press)
    listener.start()
    return listener


def _toggle_pause(paused: list[bool]) -> None:
    paused[0] = not paused[0]
    logging.info("Bot %s", "paused" if paused[0] else "resumed")


def _toggle_overlay(overlay: DebugOverlay) -> None:
    enabled = overlay.toggle()
    logging.info("Debug markers %s", "on" if enabled else "off")


def _stop_hotkeys(backend: object) -> None:
    if sys.platform == "win32":
        backend.stop()  # type: ignore[attr-defined]
        return
    backend.stop()  # type: ignore[attr-defined]


def main() -> int:
    parser = argparse.ArgumentParser(description="Farm RPG fishing bot")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show click-through overlay with ROI and detection markers",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Log detection stats every 2s while hunting",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    try:
        config = load_config()
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1

    debug_cfg = config.section("debug")
    debug_on = args.debug or bool(debug_cfg.get("enabled", False))

    overlay: DebugOverlay | None = None
    if debug_on:
        overlay = DebugOverlay(config)
        overlay.start()
        overlay.push(phase="idle", status="ROI visible")
        logging.info("Debug: water/slider frames always on. F7 = toggle markers/HUD.")

    running = [True]
    paused = [False]

    def should_run() -> bool:
        return running[0]

    def is_paused() -> bool:
        return paused[0]

    bot = FishingBot(config, should_run=should_run, is_paused=is_paused, debug_overlay=overlay)
    bot.set_verbose(args.verbose)
    hotkeys = _setup_hotkeys(bot=bot, overlay=overlay, running=running, paused=paused)

    print("Farm RPG Fishing Bot")
    print("  Управление ГЛОБАЛЬНОЕ — работает, когда фокус в игре/браузере:")
    print("  F8  — старт / стоп")
    print("  F9  — пауза / продолжить")
    if overlay is not None:
        print("  F7  — маркеры вкл/выкл (рамки ROI всегда)")
    print("  Esc — выход")
    print("  Мышь в левый верхний угол экрана — аварийный стоп (failsafe)")
    print()
    print("  Терминал для клавиш не нужен — кликайте только в игру.")
    if overlay is not None:
        print("  Голубая=WATER, жёлтая=SLIDER — всегда. F7 скрывает крестики и HUD.")
    else:
        print("  Без оверлея: .\\run.ps1   С отладкой: .\\run.ps1 --debug")

    try:
        bot.run_forever()
    finally:
        _stop_hotkeys(hotkeys)
        if overlay is not None:
            overlay.stop()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
