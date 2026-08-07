"""Shared runtime state between clock app and web UI (file-backed)."""
from __future__ import annotations

import json
import secrets
import time
from datetime import datetime
from pathlib import Path

from . import config

STATE_PATH = config.VID_DIR / "state.json"

# Virtual blank dial — not a file, always present
PUR_ID = "__pur__"
PUR_NICK = "Pur"

VIDEO_MODES = ("hand", "0", "auto")
LANGS = ("de", "en")
# Mitternacht-Slots in diesen Minuten (1 = jede Minute)
AUTO_INTERVAL_CHOICES = (1, 5, 10, 15, 30, 45, 60)


def normalize_lang(value: object) -> str:
    raw = str(value or "").strip().lower()
    if raw.startswith("en"):
        return "en"
    if raw.startswith("de"):
        return "de"
    return "de"


def normalize_auto_interval(minutes: object) -> int:
    try:
        m = int(minutes)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 60
    if m in AUTO_INTERVAL_CHOICES:
        return m
    # nächste erlaubte Wechselzeit
    return min(AUTO_INTERVAL_CHOICES, key=lambda c: abs(c - m))


def auto_interval_choices() -> list[int]:
    return list(AUTO_INTERVAL_CHOICES)


def _default() -> dict:
    return {
        "video": config.DEFAULT_VIDEO.name if config.DEFAULT_VIDEO else "dial1.mp4",
        "video_mode": "hand",  # hand | 0 | auto
        "auto_interval_min": 60,  # Minuten: 1, 5, 10, 15, 30, 45, 60
        "lang": "de",  # de | en
        "tz": "CET-1CEST,M3.5.0,M10.5.0",
        "updated": 0.0,
    }


def load() -> dict:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return _default()
        out = {**_default(), **data}
        mode = str(out.get("video_mode") or "hand")
        if mode not in VIDEO_MODES:
            out["video_mode"] = "hand"
        out["auto_interval_min"] = normalize_auto_interval(out.get("auto_interval_min", 60))
        out["lang"] = normalize_lang(out.get("lang", "de"))
        return out
    except Exception:
        return _default()


def save(data: dict) -> None:
    config.VID_DIR.mkdir(parents=True, exist_ok=True)
    data = {**load(), **data, "updated": time.time()}
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def list_videos() -> list[str]:
    """Real dial MP4 files only (no Pur)."""
    if not config.VID_DIR.is_dir():
        return []
    return sorted(p.name for p in config.VID_DIR.glob("dial*.mp4"))


def is_pur(name: str | None) -> bool:
    return (name or "") in (PUR_ID, "pur", "0", PUR_NICK)


def set_video_mode(mode: str) -> dict:
    mode = str(mode or "hand")
    if mode not in VIDEO_MODES:
        raise ValueError(mode)
    st = load()
    patch: dict = {"video_mode": mode}
    if mode == "0":
        patch["video"] = PUR_ID
    elif mode == "hand" and is_pur(st.get("video")):
        vids = list_videos()
        if vids:
            patch["video"] = vids[0]
        # sonst Pur behalten — Modus bleibt Hand (kein Auto-Wechsel auf 0)
    save(patch)
    return load()


def resolve_video(name: str | None = None) -> Path:
    st = load()
    n = name or st.get("video") or config.DEFAULT_VIDEO.name
    if is_pur(n):
        return Path(PUR_ID)  # sentinel, not a real file
    path = config.VID_DIR / Path(n).name
    if path.is_file():
        return path
    return config.DEFAULT_VIDEO


def set_video(name: str) -> Path:
    """Select a dial file or Pur. Never changes video_mode (Hand/0/Auto only via set_video_mode).

    In Automatik: overrides the current time-slot pick so swipe/list are visible immediately.
    """
    st = load()
    mode = str(st.get("video_mode") or "hand")
    if mode not in VIDEO_MODES:
        mode = "hand"
    if is_pur(name):
        patch: dict = {"video": PUR_ID, "video_mode": mode}
        out = Path(PUR_ID)
        active = PUR_ID
    else:
        path = config.VID_DIR / Path(name).name
        if not path.is_file():
            raise FileNotFoundError(name)
        patch = {"video": path.name, "video_mode": mode}
        out = path
        active = path.name
    if mode == "auto":
        now = datetime.now()
        interval = normalize_auto_interval(st.get("auto_interval_min", 60))
        patch["auto_slot_key"] = _auto_slot_key(now, interval)
        patch["auto_video"] = active
    save(patch)
    return out


def list_playlist() -> list[str]:
    """Ordered playlist for swipe / Live ◀▶: Pur first, then dial*.mp4."""
    return [PUR_ID] + list_videos()


def step_video(delta: int) -> str | None:
    """Move ±1 in playlist with wrap (last↔first). Never changes video_mode."""
    pl = list_playlist()
    if not pl:
        return None
    cur, _mode = resolve_active()
    try:
        i = pl.index(cur)
    except ValueError:
        i = 0
    n = len(pl)
    nxt = pl[(i + int(delta) + n) % n]
    set_video(nxt)
    return nxt


def set_auto_interval(minutes: object) -> dict:
    save({"auto_interval_min": normalize_auto_interval(minutes)})
    return load()


def _auto_slot_key(now: datetime, interval: int) -> str:
    """Stable key for the current midnight-aligned interval slot."""
    minutes_since_midnight = now.hour * 60 + now.minute
    slot_in_day = minutes_since_midnight // max(1, interval)
    return f"{now.toordinal()}:{interval}:{slot_in_day}"


def auto_pick(now: datetime | None = None) -> str:
    """Random dial video per slot; slots aligned to local midnight (0:00).

    Example interval 15 → new random pick at :00, :15, :30, :45.
    interval 1 → new pick every minute.
    Choice is persisted for the slot so it does not flicker.
    Manual swipe/list in Automatik sets auto_video for the current slot (may be Pur).
    """
    vids = list_videos()
    now = now or datetime.now()
    st = load()
    interval = normalize_auto_interval(st.get("auto_interval_min", 60))
    key = _auto_slot_key(now, interval)
    prev = str(st.get("auto_video") or "")
    if st.get("auto_slot_key") == key:
        if is_pur(prev):
            return PUR_ID
        if prev in vids:
            return prev
    if not vids:
        return PUR_ID
    # true random; avoid immediate repeat when possible
    pool = vids
    if len(vids) > 1 and prev in vids:
        pool = [v for v in vids if v != prev]
    pick = secrets.choice(pool)
    save({"auto_slot_key": key, "auto_video": pick})
    return pick


def resolve_active(now: datetime | None = None) -> tuple[str, str]:
    """
    Returns (active_id, mode).
    active_id is PUR_ID or a dial*.mp4 name.
    mode is always the stored video_mode (never auto-switched).
    """
    st = load()
    mode = str(st.get("video_mode") or "hand")
    if mode not in VIDEO_MODES:
        mode = "hand"
    if mode == "auto":
        return auto_pick(now), mode
    # hand und 0: gespeicherte Auswahl zeigen (Modus bleibt; 0 startet per set_video_mode auf Pur)
    v = st.get("video") or ""
    if is_pur(v):
        return PUR_ID, mode
    path = config.VID_DIR / Path(str(v)).name
    if path.is_file():
        return path.name, mode
    vids = list_videos()
    return (vids[0], mode) if vids else (PUR_ID, mode)
