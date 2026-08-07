"""Alarm/chime settings persisted like ESP /alarm.json."""
from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path
from typing import Any

from . import config

ALARM_PATH = config.VID_DIR.parent / "alarm.json"
# Web (run_web) und Display-App sind getrennte Prozesse — Cmd/Vol über Datei
CMD_PATH = config.VID_DIR.parent / "alarm_cmd.txt"
VOL_PATH = config.VID_DIR.parent / "alarm_vol.json"
# Display schreibt Test-Busy; Web liest für /api/audioStatus
STATUS_PATH = config.VID_DIR.parent / "alarm_test_status.json"
_STATUS_STALE_S = 2.5

_DEFAULT: dict[str, Any] = {
    "aa": 0,
    "ca": 0,
    "ad": 0,
    "times": ["07:00"] * 7,
    "ak": 0,
    "av": 10,
    "cv": 10,
    "cmm": 0,
    "sv": 0,
    # Stundenton-Zeitfenster (eigenständig, nicht Display-Helligkeit)
    "cf": "07:00",  # Aktiv von
    "ct": "22:00",  # Aktiv bis
    "cn": 0,  # Lautstärke nachts % (0 = aus)
    # Sekundenticktack (Tick.wav / Tock.wav)
    "ta": 0,  # aktiv
    "tv": 5,  # Lautstärke % (dezent)
    "tf": "07:00",  # Aktiv von
    "tt": "22:00",  # Aktiv bis
    "tn": 0,  # Lautstärke nachts % (0 = aus)
    "td": 1,  # nur wenn Panel an
}

_lock = threading.Lock()
_cache: dict[str, Any] | None = None
_cache_mtime: float | None = None

_cmd_lock = threading.Lock()
_pending_cmds: list[str] = []
_vol_lock = threading.Lock()
_test_mode_lock = threading.Lock()
_test_mode: str | None = None  # "alarm" | "chime" | "tick" | None


def set_test_mode(mode: str | None) -> None:
    global _test_mode
    with _test_mode_lock:
        _test_mode = mode if mode in ("alarm", "chime", "tick") else None


def get_test_mode() -> str | None:
    with _test_mode_lock:
        return _test_mode


def publish_test_status(*, busy: bool, mode: str | None = None) -> None:
    """Display-App → Datei, damit traum-web /api/audioStatus den Test sieht."""
    try:
        STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATUS_PATH.write_text(
            json.dumps(
                {
                    "busy": bool(busy),
                    "mode": mode if mode in ("alarm", "chime", "tick") else None,
                    "ts": time.time(),
                },
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass


def read_test_status() -> dict[str, Any]:
    """Web: Test-Busy aus Display-Datei (veraltet → idle)."""
    try:
        if not STATUS_PATH.is_file():
            return {"busy": False, "mode": None, "stale": True}
        raw = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {"busy": False, "mode": None, "stale": True}
        ts = float(raw.get("ts") or 0.0)
        if ts <= 0.0 or (time.time() - ts) > _STATUS_STALE_S:
            return {"busy": False, "mode": None, "stale": True}
        mode = raw.get("mode")
        if mode not in ("alarm", "chime", "tick"):
            mode = None
        return {
            "busy": bool(raw.get("busy")),
            "mode": mode,
            "stale": False,
        }
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {"busy": False, "mode": None, "stale": True}


def _parse_hhmm(s: str) -> int:
    parts = (s or "0:0").strip().split(":")
    try:
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return 0
    return max(0, min(24 * 60 - 1, h * 60 + m))


def _fmt_hhmm(s: object) -> str:
    mins = _parse_hhmm(str(s or "00:00"))
    return f"{mins // 60:02d}:{mins % 60:02d}"


def chime_active_now(cfg: dict[str, Any] | None = None, now=None) -> bool:
    """True during Stundenton Aktiv-Fenster (cf–ct)."""
    from datetime import datetime

    cfg = cfg or load()
    now = now or datetime.now()
    t = now.hour * 60 + now.minute
    a = _parse_hhmm(str(cfg.get("cf", "07:00")))
    b = _parse_hhmm(str(cfg.get("ct", "22:00")))
    if a == b:
        return True
    if a < b:
        return a <= t < b
    return t >= a or t < b


def chime_volume_pct(cfg: dict[str, Any] | None = None, now=None) -> int | None:
    """Effective Stundenton volume %; None = mute/skip (night cn=0)."""
    cfg = cfg or load()
    if chime_active_now(cfg, now):
        return max(0, min(100, int(cfg.get("cv", 10))))
    cn = max(0, min(100, int(cfg.get("cn", 0))))
    if cn <= 0:
        return None
    return cn


def pct_to_gain(pct: float | int) -> float:
    """UI 0..100 (empfundene Lautheit) → lineare Amplitude 0..1.

    Log. Hörkurve ~40 dB. Under 2%: mild fade (1% → ×0.15 of base,
    2% → 1.0) so the slider stays quieter than 2% without muting
    (sample-scale playback).
    """
    try:
        p = float(pct)
    except (TypeError, ValueError):
        p = 0.0
    p = max(0.0, min(100.0, p)) / 100.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    g = 10.0 ** (-40.0 * (1.0 - p) / 20.0)
    if 0.0 < p < 0.02:
        # linear: 1% → ×0.15, approaches 1.0 at 2%
        g *= max(0.0, -0.7 + 1.7 * (p / 0.02))
    return float(g)


def make_scaled_sound(snd: object, gain: float) -> object | None:
    """Copy a pygame Sound with PCM *= gain; use with set_volume(1.0).

    SDL_mixer only has 128 volume steps — gains below ~1/128 become mute if
    applied only via Sound.set_volume(). Sample scaling keeps 1% audible.
    """
    g = float(gain)
    if g <= 0.0:
        return None
    try:
        import numpy as np
        import pygame
        import pygame.sndarray as sndarray
    except ImportError:
        return None
    if not isinstance(snd, pygame.mixer.Sound):
        return None
    try:
        arr = sndarray.array(snd)
    except (pygame.error, ValueError, TypeError):
        return None
    dtype = arr.dtype
    if g >= 1.0:
        scaled_i = arr
    else:
        scaled = arr.astype(np.float32, copy=False) * np.float32(g)
        if np.issubdtype(dtype, np.integer):
            info = np.iinfo(dtype)
            np.clip(scaled, info.min, info.max, out=scaled)
        else:
            np.clip(scaled, -1.0, 1.0, out=scaled)
        scaled_i = scaled.astype(dtype, copy=False)
    try:
        out = sndarray.make_sound(np.ascontiguousarray(scaled_i))
    except (pygame.error, ValueError, TypeError):
        return None
    out.set_volume(1.0)
    return out


def tick_active_now(cfg: dict[str, Any] | None = None, now=None) -> bool:
    """True during Sekundenticktack Aktiv-Fenster (tf–tt)."""
    from datetime import datetime

    cfg = cfg or load()
    now = now or datetime.now()
    t = now.hour * 60 + now.minute
    a = _parse_hhmm(str(cfg.get("tf", "07:00")))
    b = _parse_hhmm(str(cfg.get("tt", "22:00")))
    if a == b:
        return True
    if a < b:
        return a <= t < b
    return t >= a or t < b


def tick_volume_pct(cfg: dict[str, Any] | None = None, now=None) -> int | None:
    """Effective tick volume %; None = mute/skip."""
    cfg = cfg or load()
    if int(cfg.get("ta", 0)) != 1:
        return None
    if tick_active_now(cfg, now):
        return max(0, min(100, int(cfg.get("tv", 5))))
    tn = max(0, min(100, int(cfg.get("tn", 0))))
    if tn <= 0:
        return None
    return tn


def _migrate_chime_schedule(raw: dict[str, Any]) -> dict[str, Any]:
    """Once: copy former brightness hitchhikers into cf/ct/cn if missing."""
    if all(k in raw for k in ("cf", "ct", "cn")):
        return raw
    try:
        from . import brightness

        b = brightness.load()
    except Exception:
        b = {}
    out = dict(raw)
    out.setdefault("cf", b.get("day_from", _DEFAULT["cf"]))
    out.setdefault("ct", b.get("day_to", _DEFAULT["ct"]))
    out.setdefault("cn", b.get("night_pct", _DEFAULT["cn"]))
    return out


def _normalize(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(_DEFAULT)
    for k in _DEFAULT:
        if k in data:
            out[k] = data[k]
    times = out.get("times")
    if not isinstance(times, list) or len(times) != 7:
        at = str(data.get("at") or out["times"][0] if out["times"] else "07:00")
        out["times"] = [at] * 7
    else:
        out["times"] = [str(t or "07:00") for t in times]
    out["cf"] = _fmt_hhmm(out.get("cf"))
    out["ct"] = _fmt_hhmm(out.get("ct"))
    out["tf"] = _fmt_hhmm(out.get("tf"))
    out["tt"] = _fmt_hhmm(out.get("tt"))
    for key in (
        "aa",
        "ca",
        "ad",
        "ak",
        "av",
        "cv",
        "cmm",
        "sv",
        "cn",
        "ta",
        "tv",
        "tn",
        "td",
    ):
        try:
            out[key] = int(out[key])
        except (TypeError, ValueError):
            out[key] = int(_DEFAULT[key])  # type: ignore[arg-type]
    out["av"] = max(0, min(100, out["av"]))
    out["cv"] = max(0, min(100, out["cv"]))
    out["cn"] = max(0, min(100, out["cn"]))
    out["tv"] = max(0, min(100, out["tv"]))
    out["tn"] = max(0, min(100, out["tn"]))
    out["ta"] = 1 if out["ta"] else 0
    out["td"] = 1 if out["td"] else 0
    return out


def load() -> dict[str, Any]:
    """Immer aktuelle alarm.json — Cache nur gültig solange mtime gleich (Web≠Display)."""
    global _cache, _cache_mtime
    with _lock:
        mtime: float | None = None
        try:
            if ALARM_PATH.is_file():
                mtime = float(ALARM_PATH.stat().st_mtime)
        except OSError:
            mtime = None
        if (
            _cache is not None
            and mtime is not None
            and _cache_mtime is not None
            and mtime == _cache_mtime
        ):
            return dict(_cache)
        if ALARM_PATH.is_file():
            try:
                raw = json.loads(ALARM_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    need_write = not all(k in raw for k in ("cf", "ct", "cn"))
                    raw = _migrate_chime_schedule(raw)
                    _cache = _normalize(raw)
                    _cache_mtime = mtime
                    if need_write:
                        ALARM_PATH.write_text(
                            json.dumps(_cache, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8",
                        )
                        try:
                            _cache_mtime = float(ALARM_PATH.stat().st_mtime)
                        except OSError:
                            pass
                    return dict(_cache)
            except (OSError, json.JSONDecodeError, TypeError):
                pass
        _cache = dict(_DEFAULT)
        _cache["times"] = list(_DEFAULT["times"])
        _cache_mtime = mtime
        return dict(_cache)


def save(patch: dict[str, Any]) -> dict[str, Any]:
    global _cache, _cache_mtime
    with _lock:
        # Immer von Disk lesen wenn möglich — nicht nur Prozess-Cache (Web-Schreiben)
        if ALARM_PATH.is_file():
            try:
                raw = json.loads(ALARM_PATH.read_text(encoding="utf-8"))
                cur = _normalize(raw) if isinstance(raw, dict) else dict(_DEFAULT)
            except (OSError, json.JSONDecodeError, TypeError):
                cur = dict(_cache) if _cache is not None else dict(_DEFAULT)
                if "times" not in cur:
                    cur["times"] = list(_DEFAULT["times"])
        elif _cache is not None:
            cur = dict(_cache)
        else:
            cur = dict(_DEFAULT)
            cur["times"] = list(_DEFAULT["times"])
        merged = _normalize({**cur, **patch})
        ALARM_PATH.parent.mkdir(parents=True, exist_ok=True)
        ALARM_PATH.write_text(
            json.dumps(merged, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        _cache = merged
        try:
            _cache_mtime = float(ALARM_PATH.stat().st_mtime)
        except OSError:
            _cache_mtime = None
        return dict(merged)


def request_live_volume(av: int, cv: int, tv: int) -> None:
    """Live-Lautstärke an Display-App (pygame.mixer läuft nur dort)."""
    with _vol_lock:
        try:
            VOL_PATH.parent.mkdir(parents=True, exist_ok=True)
            VOL_PATH.write_text(
                json.dumps(
                    {
                        "av": max(0, min(100, int(av))),
                        "cv": max(0, min(100, int(cv))),
                        "tv": max(0, min(100, int(tv))),
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
        except OSError:
            pass


def take_live_volume() -> dict[str, int] | None:
    with _vol_lock:
        try:
            if not VOL_PATH.is_file():
                return None
            raw = json.loads(VOL_PATH.read_text(encoding="utf-8"))
            try:
                VOL_PATH.unlink()
            except OSError:
                pass
            if not isinstance(raw, dict):
                return None
            return {
                "av": max(0, min(100, int(raw.get("av", 10)))),
                "cv": max(0, min(100, int(raw.get("cv", 10)))),
                "tv": max(0, min(100, int(raw.get("tv", 5)))),
            }
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return None


def request_cmd(cmd: str) -> None:
    """Von Web-API: Befehl anhängen (Queue — Stop darf Start nicht überschreiben)."""
    global _pending_cmds
    text = str(cmd or "").strip()
    if not text:
        return
    with _cmd_lock:
        lines: list[str] = []
        try:
            if CMD_PATH.is_file():
                lines = [
                    ln.strip()
                    for ln in CMD_PATH.read_text(encoding="utf-8").splitlines()
                    if ln.strip()
                ]
        except OSError:
            lines = []
        # In-Prozess-Queue mitziehen (falls Display selbst request_cmd nutzt)
        for c in _pending_cmds:
            if c not in lines:
                lines.append(c)
        lines.append(text)
        _pending_cmds = list(lines)
        try:
            CMD_PATH.parent.mkdir(parents=True, exist_ok=True)
            CMD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass


def take_cmds() -> list[str]:
    """In Display-App: alle pending Web-Befehle (Reihenfolge erhalten)."""
    global _pending_cmds
    with _cmd_lock:
        cmds: list[str] = []
        try:
            if CMD_PATH.is_file():
                raw = CMD_PATH.read_text(encoding="utf-8")
                try:
                    CMD_PATH.unlink()
                except OSError:
                    pass
                cmds.extend(
                    ln.strip() for ln in raw.splitlines() if ln.strip()
                )
        except OSError:
            pass
        for c in _pending_cmds:
            if c not in cmds:
                cmds.append(c)
        _pending_cmds = []
        return cmds


def take_cmd() -> str | None:
    """Kompatibilität: ersten Befehl; Rest bleibt in der Queue."""
    global _pending_cmds
    cmds = take_cmds()
    if not cmds:
        return None
    rest = cmds[1:]
    if rest:
        with _cmd_lock:
            _pending_cmds = rest + _pending_cmds
            try:
                CMD_PATH.parent.mkdir(parents=True, exist_ok=True)
                extra: list[str] = []
                if CMD_PATH.is_file():
                    extra = [
                        ln.strip()
                        for ln in CMD_PATH.read_text(encoding="utf-8").splitlines()
                        if ln.strip()
                    ]
                merged = rest + [c for c in extra if c not in rest]
                CMD_PATH.write_text("\n".join(merged) + "\n", encoding="utf-8")
            except OSError:
                pass
    return cmds[0]


def alarmsounds_dir() -> Path:
    return config.VID_DIR.parent / "sounds" / "alarmsounds"


def list_alarm_tracks() -> list[str]:
    """Alarm files in alarmsounds/; WAV preferred over MP3 for same stem."""
    d = alarmsounds_dir()
    if not d.is_dir():
        return []
    by_stem: dict[str, Path] = {}
    for p in d.iterdir():
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext not in (".wav", ".mp3"):
            continue
        stem = p.stem.lower()
        prev = by_stem.get(stem)
        if prev is None or (ext == ".wav" and prev.suffix.lower() != ".wav"):
            by_stem[stem] = p
    return sorted(p.name for p in by_stem.values())


def resolve_alarm_path(ak: int | None = None) -> Path | None:
    """ak=0 → random; ak>=1 → N-th track in list_alarm_tracks() order."""
    tracks = list_alarm_tracks()
    if not tracks:
        return None
    if ak is None:
        ak = int(load().get("ak", 0))
    ak = int(ak)
    if ak <= 0:
        name = random.choice(tracks)
    else:
        idx = ak - 1
        if idx < 0 or idx >= len(tracks):
            return None
        name = tracks[idx]
    p = alarmsounds_dir() / name
    return p if p.is_file() else None
