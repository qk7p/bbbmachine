"""Monitor geometry helpers (mss)."""

from __future__ import annotations

import mss


def get_monitor(monitor_index: int = 1) -> dict[str, int]:
    with mss.MSS() as sct:
        if monitor_index < 1 or monitor_index >= len(sct.monitors):
            raise ValueError(
                f"Monitor {monitor_index} not found. Use 1..{len(sct.monitors) - 1}"
            )
        return dict(sct.monitors[monitor_index])


def list_monitors() -> None:
    with mss.MSS() as sct:
        for i, mon in enumerate(sct.monitors):
            if i == 0:
                print(f"  [{i}] all displays (virtual): {mon['width']}x{mon['height']}")
            else:
                print(
                    f"  [{i}] left={mon['left']} top={mon['top']} "
                    f"{mon['width']}x{mon['height']}"
                )
