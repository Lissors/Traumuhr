"""Live screen preview for the web UI (JPEG / MJPEG).

Display-App und always-on traum-web laufen oft in getrennten Prozessen —
Frames und Viewer-Heartbeat daher über Dateien unter assets/ (nicht nur RAM).
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np

from . import config

_lock = threading.Lock()
_jpeg: bytes = b""
_seq = 0
_last_view = 0.0
_last_pub = 0.0

# Encode only while someone is watching; ~15 fps, half-res
_VIEW_TTL_S = 10.0
_MIN_INTERVAL_S = 1.0 / 15.0
_SCALE = 0.5
_JPEG_QUALITY = 70

_JPEG_PATH: Path = config.VID_DIR.parent / "preview.jpg"
_VIEW_PATH: Path = config.VID_DIR.parent / "preview_view"
_SEQ_PATH: Path = config.VID_DIR.parent / "preview_seq"


def _touch_view() -> None:
    try:
        _VIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
        _VIEW_PATH.write_text(f"{time.time():.3f}\n", encoding="utf-8")
    except OSError:
        pass


def _view_file_active() -> bool:
    try:
        if not _VIEW_PATH.is_file():
            return False
        t = float(_VIEW_PATH.read_text(encoding="utf-8").strip())
        return (time.time() - t) < _VIEW_TTL_S
    except (OSError, ValueError):
        return False


def viewers_active() -> bool:
    if (time.monotonic() - _last_view) < _VIEW_TTL_S:
        return True
    return _view_file_active()


def mark_view() -> None:
    global _last_view
    _last_view = time.monotonic()
    _touch_view()


def _write_jpeg(raw: bytes, seq: int) -> None:
    try:
        _JPEG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = _JPEG_PATH.with_suffix(".jpg.tmp")
        tmp.write_bytes(raw)
        tmp.replace(_JPEG_PATH)
        _SEQ_PATH.write_text(f"{seq}\n", encoding="utf-8")
    except OSError as e:
        print(f"Preview write: {e}", flush=True)


def _read_jpeg() -> bytes:
    try:
        if _JPEG_PATH.is_file():
            data = _JPEG_PATH.read_bytes()
            if data:
                return data
    except OSError:
        pass
    return b""


def _read_seq() -> int:
    try:
        if _SEQ_PATH.is_file():
            return int(_SEQ_PATH.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    return 0


def publish(surface) -> None:
    """Capture pygame Surface → JPEG (no-op if no viewers / too soon)."""
    global _jpeg, _seq, _last_pub
    if not viewers_active():
        return
    now = time.monotonic()
    if now - _last_pub < _MIN_INTERVAL_S:
        return
    _last_pub = now

    try:
        import pygame
        import cv2
    except ImportError:
        return

    try:
        arr = pygame.surfarray.array3d(surface)  # (W, H, 3) RGB
        arr = np.transpose(arr, (1, 0, 2))  # (H, W, 3)
        if _SCALE != 1.0:
            arr = cv2.resize(
                arr,
                (0, 0),
                fx=_SCALE,
                fy=_SCALE,
                interpolation=cv2.INTER_AREA,
            )
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        ok, buf = cv2.imencode(
            ".jpg",
            bgr,
            [int(cv2.IMWRITE_JPEG_QUALITY), _JPEG_QUALITY],
        )
        if not ok:
            return
        raw = buf.tobytes()
    except Exception as e:
        print(f"Preview encode: {e}", flush=True)
        return

    with _lock:
        _jpeg = raw
        _seq += 1
        seq = _seq
    _write_jpeg(raw, seq)


def jpeg_bytes() -> bytes:
    mark_view()
    data = _read_jpeg()
    if data:
        return data
    with _lock:
        return _jpeg


def seq() -> int:
    file_seq = _read_seq()
    with _lock:
        return max(_seq, file_seq)
