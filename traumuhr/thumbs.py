"""Cached JPEG thumbnails for dial videos (auto-refresh when file changes)."""
from __future__ import annotations

from pathlib import Path

from . import config

THUMB_DIR = config.VID_DIR / "thumbs"
THUMB_W = 120


def thumb_path(video: str) -> Path:
    stem = Path(video).stem
    return THUMB_DIR / f"{stem}.jpg"


def _stamp_path(video: str) -> Path:
    return thumb_path(video).with_suffix(".stamp")


def _src_sig(src: Path) -> str:
    st = src.stat()
    # mtime_ns + size → detects replace even if timestamps are preserved oddly
    return f"{st.st_mtime_ns}:{st.st_size}"


def invalidate(video: str) -> None:
    name = Path(video).name
    for p in (thumb_path(name), _stamp_path(name)):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def video_rev(video: str) -> int:
    """Cache-buster for URLs; changes when the video file changes."""
    from . import state

    if state.is_pur(video):
        return 1
    src = config.VID_DIR / Path(video).name
    try:
        st = src.stat()
        return int(st.st_mtime_ns // 1_000_000) ^ (st.st_size & 0xFFFFFFFF)
    except OSError:
        return 0


def _ensure_pur_thumb() -> Path | None:
    from . import state

    out = thumb_path(state.PUR_ID)
    stamp = _stamp_path(state.PUR_ID)
    sig = "pur:1"
    try:
        if out.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8") == sig:
            return out
    except OSError:
        pass
    try:
        import cv2  # type: ignore
        import numpy as np
    except Exception:
        return None
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    img = np.zeros((THUMB_W, THUMB_W, 3), dtype=np.uint8)
    tmp = out.with_suffix(".tmp.jpg")
    if not cv2.imwrite(str(tmp), img, [int(cv2.IMWRITE_JPEG_QUALITY), 82]):
        return None
    tmp.replace(out)
    stamp.write_text(sig, encoding="utf-8")
    return out


def ensure_thumb(video: str) -> Path | None:
    """Return path to JPEG thumb, regenerating when the video file changed."""
    from . import state

    if state.is_pur(video):
        return _ensure_pur_thumb()

    name = Path(video).name
    src = config.VID_DIR / name
    if not src.is_file():
        return None
    out = thumb_path(name)
    stamp = _stamp_path(name)
    try:
        sig = _src_sig(src)
        if out.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8") == sig:
            return out
    except OSError:
        pass

    try:
        import cv2  # type: ignore
    except Exception:
        return None

    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(src))
    try:
        ok, frame = False, None
        for _ in range(8):
            ok, frame = cap.read()
            if ok and frame is not None:
                break
        if not ok or frame is None:
            return None
        h, w = frame.shape[:2]
        if w < 1 or h < 1:
            return None
        nh = max(1, int(round(h * (THUMB_W / float(w)))))
        small = cv2.resize(frame, (THUMB_W, nh), interpolation=cv2.INTER_AREA)
        tmp = out.with_suffix(".tmp.jpg")
        if not cv2.imwrite(str(tmp), small, [int(cv2.IMWRITE_JPEG_QUALITY), 82]):
            return None
        tmp.replace(out)
        stamp.write_text(_src_sig(src), encoding="utf-8")
        return out
    finally:
        cap.release()
