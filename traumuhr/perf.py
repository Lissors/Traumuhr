"""Display-loop FPS meter (Pi panel / pygame flip rate)."""
from __future__ import annotations

import threading
import time

from . import config

_lock = threading.Lock()
_frames = 0
_window_t0 = time.monotonic()
_fps = 0.0
_samples: list[float] = []


def tick() -> None:
    """Call once per rendered frame (after display.flip)."""
    global _frames, _window_t0, _fps
    with _lock:
        _frames += 1
        now = time.monotonic()
        elapsed = now - _window_t0
        if elapsed >= 1.0:
            _fps = _frames / elapsed
            _samples.append(_fps)
            if len(_samples) > 60:
                del _samples[: len(_samples) - 60]
            _frames = 0
            _window_t0 = now


def status() -> dict:
    with _lock:
        recent = list(_samples[-5:])
        avg = sum(recent) / len(recent) if recent else _fps
        return {
            "display_fps": round(_fps, 2),
            "display_fps_avg5": round(avg, 2),
            "target_fps": int(config.TARGET_FPS),
            "preview_viewers": False,  # filled by web if useful
        }
