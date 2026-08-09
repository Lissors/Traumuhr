"""Sound events for phone Live view (Display-App → file → traum-web).

Ring buffer of recent play events so /live can mirror tick/chime/alarm WAVs
in the browser (no HDMI audio stream).

Also keeps a sticky ``active`` snapshot (alarm/chime) so late joiners or
Ton-an restore can catch a ringing alarm after ticks flushed the ring.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from . import config

PATH: Path = config.VID_DIR.parent / "sound_events.json"
_MAX = 64
_lock = threading.Lock()
_seq = 0
_events: list[dict[str, Any]] = []
# Sticky: last unretracted alarm/chime (ticks never overwrite this).
_active: dict[str, Any] | None = None


def _load() -> None:
    global _seq, _events, _active
    try:
        if not PATH.is_file():
            return
        raw = json.loads(PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return
        _seq = int(raw.get("seq") or 0)
        ev = raw.get("events")
        if isinstance(ev, list):
            _events = [e for e in ev if isinstance(e, dict)][-_MAX:]
        act = raw.get("active")
        _active = act if isinstance(act, dict) and act.get("kind") in (
            "alarm",
            "chime",
        ) else None
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass


def _save() -> None:
    try:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "seq": _seq,
            "events": _events[-_MAX:],
            "active": _active,
        }
        tmp = PATH.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp.replace(PATH)
    except OSError as e:
        print(f"sound_events write: {e}", flush=True)


def _trim() -> None:
    """Prefer dropping old ticks so chime/alarm history survives longer."""
    global _events
    while len(_events) > _MAX:
        drop_i = None
        for i, e in enumerate(_events):
            if e.get("kind") == "tick":
                drop_i = i
                break
        if drop_i is None:
            _events.pop(0)
        else:
            _events.pop(drop_i)


def _apply_active(ev: dict[str, Any]) -> None:
    global _active
    kind = ev.get("kind")
    if kind == "alarm":
        _active = {
            k: ev[k]
            for k in ("kind", "i", "ak", "vol", "loop", "seq", "ts")
            if k in ev
        }
        _active["kind"] = "alarm"
    elif kind == "chime":
        _active = {
            k: ev[k]
            for k in ("kind", "h", "m", "cmm", "sv", "count", "vol", "loop", "seq", "ts")
            if k in ev
        }
        _active["kind"] = "chime"
    elif kind == "stop":
        target = str(ev.get("target") or "all")
        if target == "all":
            _active = None
        elif _active and _active.get("kind") == target:
            _active = None


_load()


def publish(**fields: Any) -> int:
    """Append one event; returns new seq. Only call when audio actually starts/stops."""
    global _seq, _events
    with _lock:
        _seq += 1
        ev = {"seq": _seq, "ts": time.time(), **fields}
        _events.append(ev)
        _trim()
        _apply_active(ev)
        _save()
        return _seq


def publish_tick(*, which: str, vol: float) -> None:
    """which: 'tick' (i=0) or 'tock' (i=1)."""
    i = 0 if which == "tick" else 1
    publish(kind="tick", i=i, vol=float(vol), loop=False)


def publish_chime(
    *,
    h: int,
    m: int,
    cmm: int,
    sv: int,
    count: int,
    vol: float,
) -> None:
    publish(
        kind="chime",
        h=int(h),
        m=int(m),
        cmm=int(cmm),
        sv=int(sv),
        count=max(0, int(count)),
        vol=float(vol),
        loop=False,
    )


def publish_alarm(*, vol: float, loop: bool, ak: int = 0) -> None:
    publish(kind="alarm", i=0, ak=int(ak), vol=float(vol), loop=bool(loop))


def publish_stop(*, target: str = "all") -> None:
    """target: alarm | chime | all — phone stops matching playback."""
    publish(kind="stop", target=str(target or "all"))


def read_since(since: int = 0) -> dict[str, Any]:
    """Events with seq > since (oldest first), plus current seq and sticky active.

    Always reads from disk so traum-web (separate process) sees Display events.
    """
    since = max(0, int(since))
    try:
        if not PATH.is_file():
            return {"seq": 0, "events": [], "active": None}
        raw = json.loads(PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {"seq": 0, "events": [], "active": None}
        seq = int(raw.get("seq") or 0)
        ev = raw.get("events")
        if not isinstance(ev, list):
            ev = []
        out = [
            e
            for e in ev
            if isinstance(e, dict) and int(e.get("seq") or 0) > since
        ]
        act = raw.get("active")
        if not isinstance(act, dict) or act.get("kind") not in ("alarm", "chime"):
            act = None
        return {"seq": seq, "events": out, "active": act}
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {"seq": 0, "events": [], "active": None}
