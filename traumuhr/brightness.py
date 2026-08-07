"""Scheduled display brightness + optional panel power (wlopm)."""
from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

from . import config

PATH = config.VID_DIR.parent / "brightness.json"

_DEFAULT = {
    "day_from": "07:00",
    "day_to": "22:00",
    "day_pct": 100,
    "night_pct": 0,  # 0% + panel_power → wlopm off
    "panel_power": True,  # bei 0%: Panel aus (wlopm), Audio stumm gegen Knacken
}

_panel_off = False
_unmute_at = 0.0
_last_log = ""
_last_off_assert = 0.0
_OFF_REASSERT_S = 3.0  # wlopm erneut, falls Compositor/kanshi HDMI wieder anmacht
_defer_audio_restore = False  # Panel an (Vor-Alarm), Audio bleibt stumm bis Wecker
_post_alarm_t0 = 0.0
_post_alarm_dur = 60.0
_post_alarm_from = 100.0
_post_alarm_to = 0.0
_ALARM_FADE_S = 60.0  # Vor-Alarm / nach Aus (Pflichtenheft: 1 Min)


def _parse_hhmm(s: str) -> int:
    """Return minutes since midnight."""
    parts = (s or "0:0").strip().split(":")
    try:
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return 0
    return max(0, min(24 * 60 - 1, h * 60 + m))


def _fmt_hhmm(mins: int) -> str:
    mins = mins % (24 * 60)
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _clamp_pct(v: object, default: int = 100) -> int:
    try:
        p = int(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        p = default
    return max(0, min(100, p))


def normalize(data: dict | None) -> dict:
    d = {**_DEFAULT, **(data or {})}
    day_from = _fmt_hhmm(_parse_hhmm(str(d.get("day_from", _DEFAULT["day_from"]))))
    day_to = _fmt_hhmm(_parse_hhmm(str(d.get("day_to", _DEFAULT["day_to"]))))
    return {
        "day_from": day_from,
        "day_to": day_to,
        "day_pct": _clamp_pct(d.get("day_pct"), 100),
        "night_pct": _clamp_pct(d.get("night_pct"), 0),
        "panel_power": bool(d.get("panel_power", True)),
    }


def load() -> dict:
    try:
        raw = json.loads(PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            out = normalize(raw)
            out["updated"] = float(raw.get("updated") or 0.0)
            return out
    except Exception:
        pass
    out = normalize(None)
    out["updated"] = 0.0
    return out


def save(patch: dict) -> dict:
    cur = normalize({**load(), **patch})
    PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {**cur, "updated": time.time()}
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(PATH)
    return {**cur, "updated": payload["updated"]}


def is_day_phase(now: datetime | None = None, cfg: dict | None = None) -> bool:
    """True during the configured active (hell) window (hard edges)."""
    cfg = normalize(cfg or load())
    now = now or datetime.now()
    t = now.hour * 60 + now.minute
    a = _parse_hhmm(cfg["day_from"])
    b = _parse_hhmm(cfg["day_to"])
    if a == b:
        return True
    if a < b:
        return a <= t < b
    return t >= a or t < b


def _sec_of_day(now: datetime) -> float:
    return (
        now.hour * 3600
        + now.minute * 60
        + now.second
        + now.microsecond * 1e-6
    )


def _smoothstep(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def _ramp_u(sec: float, boundary_sec: float, ramp_s: float) -> float | None:
    """Progress 0..1 in the window [boundary-ramp, boundary]; else None."""
    if ramp_s <= 1e-6:
        return None
    day_s = 86400.0
    delta = (sec - (boundary_sec - ramp_s)) % day_s
    if delta > ramp_s:
        return None
    return delta / ramp_s


def current_pct(now: datetime | None = None, cfg: dict | None = None) -> float:
    """Brightness % with soft ramp starting BRIGHT_RAMP_S before each edge."""
    cfg = normalize(cfg or load())
    now = now or datetime.now()
    day_p = float(cfg["day_pct"])
    night_p = float(cfg["night_pct"])
    a_sec = float(_parse_hhmm(cfg["day_from"]) * 60)
    b_sec = float(_parse_hhmm(cfg["day_to"]) * 60)
    if a_sec == b_sec:
        return day_p

    ramp_s = float(getattr(config, "BRIGHT_RAMP_S", 60.0))
    sec = _sec_of_day(now)

    u_day = _ramp_u(sec, a_sec, ramp_s)
    if u_day is not None:
        return night_p + (day_p - night_p) * _smoothstep(u_day)

    u_night = _ramp_u(sec, b_sec, ramp_s)
    if u_night is not None:
        return day_p + (night_p - day_p) * _smoothstep(u_night)

    if is_day_phase(now, cfg):
        return day_p
    return night_p


def status(now: datetime | None = None) -> dict:
    cfg = load()
    now = now or datetime.now()
    day = is_day_phase(now, cfg)
    pct = current_pct(now, cfg)
    return {
        **cfg,
        "phase": "hell" if day else "dunkel",
        "pct": round(pct, 2),
        "night_from": cfg["day_to"],
        "night_to": cfg["day_from"],
        "ramp_s": float(getattr(config, "BRIGHT_RAMP_S", 60.0)),
        "panel_off": _panel_off,
    }


def panel_is_off() -> bool:
    """True while wlopm has turned the HDMI panel off."""
    return bool(_panel_off)


def overlay_alpha(pct: float | int) -> int:
    """Black overlay alpha for pygame SRCALPHA (0 = full bright, 255 = black)."""
    try:
        p = float(pct)
    except (TypeError, ValueError):
        p = 100.0
    p = max(0.0, min(100.0, p))
    return int(round(255 * (1.0 - p / 100.0)))


def _ensure_panel_on_quiet() -> None:
    """Panel an für Vor-Alarm-Fade; HDMI-Audio bleibt aus (weniger Knack)."""
    global _panel_off, _defer_audio_restore, _last_log
    if not _panel_off:
        return
    if _wlopm(True):
        _panel_off = False
        _restore_portrait()
        _defer_audio_restore = True
        msg = "Panel: an (Vor-Alarm Fade)"
        if msg != _last_log:
            print(msg, flush=True)
            _last_log = msg


def begin_post_alarm_dim(duration_s: float | None = None) -> None:
    """Nach Alarm-Aus: zur Plan-Helligkeit (Nacht→0/Panel aus; Tag→Tag bleiben)."""
    global _post_alarm_t0, _post_alarm_dur, _post_alarm_from, _post_alarm_to
    cfg = load()
    _post_alarm_from = float(cfg["day_pct"])
    # Nicht immer night_pct — morgens wäre das Panel-Aus + sofort wieder Tag.
    _post_alarm_to = float(current_pct())
    if abs(_post_alarm_from - _post_alarm_to) < 1.0:
        _post_alarm_t0 = 0.0
        print(
            f"Helligkeit: Alarm-Aus → Plan {_post_alarm_to:.0f}% (kein Fade)",
            flush=True,
        )
        return
    _post_alarm_dur = float(
        duration_s if duration_s is not None else _ALARM_FADE_S
    )
    _post_alarm_t0 = time.monotonic()
    print(
        f"Helligkeit: Alarm-Aus → {_post_alarm_dur:.0f}s "
        f"{_post_alarm_from:.0f}%→{_post_alarm_to:.0f}%",
        flush=True,
    )


def cancel_post_alarm_dim() -> None:
    global _post_alarm_t0
    _post_alarm_t0 = 0.0


def post_alarm_dim_active() -> bool:
    return _post_alarm_t0 > 0.0


def post_alarm_pct() -> float | None:
    """Aktuelle % während Nach-Alarm-Fade; None wenn inaktiv/fertig."""
    global _post_alarm_t0
    if _post_alarm_t0 <= 0.0:
        return None
    dur = max(0.05, _post_alarm_dur)
    u = (time.monotonic() - _post_alarm_t0) / dur
    if u >= 1.0:
        _post_alarm_t0 = 0.0
        return None
    return _post_alarm_from + (_post_alarm_to - _post_alarm_from) * _smoothstep(u)


def pre_alarm_pct(now: datetime | None = None) -> float | None:
    """1 Min vor Weckzeit: Nacht→Tag hochdimmen (nur in der Nachtphase)."""
    from . import alarm_cfg

    now = now or datetime.now()
    acfg = alarm_cfg.load()
    if int(acfg.get("aa", 0)) != 1:
        return None
    if is_day_phase(now):
        return None
    day = int(now.weekday())
    if not ((int(acfg.get("ad", 0)) >> day) & 1):
        return None
    times = acfg.get("times") or ["07:00"] * 7
    want = str(times[day] if day < len(times) else "07:00")
    alarm_sec = float(_parse_hhmm(want) * 60)
    sec = _sec_of_day(now)
    ramp_s = float(_ALARM_FADE_S)
    delta = (sec - (alarm_sec - ramp_s)) % 86400.0
    if delta >= ramp_s:
        return None
    bcfg = load()
    night_p = float(bcfg["night_pct"])
    day_p = float(bcfg["day_pct"])
    _ensure_panel_on_quiet()
    u = _smoothstep(delta / ramp_s)
    return night_p + (day_p - night_p) * u


def day_pct_value() -> float:
    return float(load()["day_pct"])


def _wayland_env() -> dict[str, str]:
    env = os.environ.copy()
    xdg = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    env["XDG_RUNTIME_DIR"] = xdg
    for name in ("wayland-0", "wayland-1"):
        sock = Path(xdg) / name
        if sock.exists():
            env["WAYLAND_DISPLAY"] = name
            break
    return env


def _run(cmd: list[str], timeout: float = 3.0) -> bool:
    try:
        r = subprocess.run(
            cmd,
            env=_wayland_env(),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _pw_dump() -> list:
    try:
        r = subprocess.run(
            ["pw-dump"],
            env=_wayland_env(),
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
        if r.returncode != 0 or not r.stdout:
            return []
        data = json.loads(r.stdout)
        return data if isinstance(data, list) else []
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return []


def _hdmi_audio_device_ids() -> list[str]:
    """PipeWire Device IDs for vc4-hdmi cards (not Dummy sink)."""
    ids: list[str] = []
    for n in _pw_dump():
        if not isinstance(n, dict) or n.get("type") != "PipeWire:Interface:Device":
            continue
        props = ((n.get("info") or {}).get("props")) or {}
        name = str(props.get("device.name") or "")
        card = str(props.get("alsa.card_name") or props.get("device.nick") or "")
        if "hdmi" not in name.lower() and "hdmi" not in card.lower():
            continue
        nid = n.get("id")
        if nid is not None:
            ids.append(str(nid))
    return ids


def _destroy_audio_out_streams() -> int:
    """Drop active PipeWire Stream/Output/Audio nodes (releases HDMI link)."""
    killed = 0
    for n in _pw_dump():
        if not isinstance(n, dict) or n.get("type") != "PipeWire:Interface:Node":
            continue
        props = ((n.get("info") or {}).get("props")) or {}
        if props.get("media.class") != "Stream/Output/Audio":
            continue
        nid = n.get("id")
        if nid is None:
            continue
        if _run(["pw-cli", "destroy", str(nid)], timeout=2.0):
            killed += 1
    return killed


# Gleicher Headroom wie Multimedia (traum-volume-apply → Pulse 200%).
# 1.0 nach Restore machte Tick/Gong nach Reboot spürbar leiser.
_SINK_HEADROOM = "2.0"


def _audio_silence_for_panel() -> list[str]:
    """Stand vom guten 'leichten Pups': mute + Profil 0 + 1.4s, dann wlopm."""
    devs = _hdmi_audio_device_ids()
    try:
        from . import audio

        audio.player.release_device()
    except Exception:
        pass
    _destroy_audio_out_streams()
    _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0"], timeout=2.0)
    _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"], timeout=2.0)
    for dev in devs:
        _run(["wpctl", "set-profile", dev, "0"], timeout=2.5)
    time.sleep(1.4)
    return devs


def _audio_restore_after_panel(devs: list[str] | None) -> None:
    for dev in devs or []:
        _run(["wpctl", "set-profile", dev, "1"], timeout=2.5)
    time.sleep(0.35)
    _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], timeout=2.0)
    _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", _SINK_HEADROOM], timeout=2.0)


_panel_audio_devs: list[str] = []


def _wlopm(on: bool) -> bool:
    flag = "--on" if on else "--off"
    return _run(["wlopm", flag, "HDMI-A-1"], timeout=4.0)


def _restore_portrait() -> None:
    try:
        subprocess.Popen(
            ["kanshi"],
            env=_wayland_env(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass
    _run(
        [
            "wlr-randr",
            "--output",
            "HDMI-A-1",
            "--mode",
            "1024x600",
            "--transform",
            "90",
        ],
        timeout=3.0,
    )


def _default_sink_is_dummy() -> bool:
    try:
        r = subprocess.run(
            ["wpctl", "status"],
            env=_wayland_env(),
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    in_audio = False
    for raw in (r.stdout or "").splitlines():
        s = raw.replace("│", " ").replace("├", " ").replace("└", " ").strip()
        if s.startswith("Audio"):
            in_audio = True
            continue
        if in_audio and s.startswith("Video"):
            break
        if in_audio and "*" in s:
            low = s.lower()
            return "dummy" in low or "null" in low or "auto_null" in low
    return True  # kein Default-Sink → behandeln wie tot


def _sink_volume_level() -> float | None:
    try:
        r = subprocess.run(
            ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
            env=_wayland_env(),
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    out = (r.stdout or "").lower().replace(",", ".")
    # "Volume: 2.00" / "Volume: 1.00 [MUTED]"
    for part in out.split():
        try:
            return float(part)
        except ValueError:
            continue
    return None


def _sink_muted_or_zero() -> bool:
    try:
        r = subprocess.run(
            ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
            env=_wayland_env(),
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return True
    out = (r.stdout or "").lower()
    if "muted" in out:
        return True
    level = _sink_volume_level()
    return level is None or level <= 0.001


def _sink_below_headroom() -> bool:
    level = _sink_volume_level()
    return level is None or level < 1.95


def ensure_hdmi_audio() -> None:
    """HDMI-Stereo + hörbar (nicht Dummy, nicht stumm, Headroom wie Multimedia)."""
    global _panel_audio_devs, _unmute_at
    need = bool(
        _panel_audio_devs
        or _unmute_at
        or _default_sink_is_dummy()
        or _sink_muted_or_zero()
        or _sink_below_headroom()
    )
    if not need:
        return
    devs = _panel_audio_devs or _hdmi_audio_device_ids()
    _audio_restore_after_panel(devs)
    _panel_audio_devs = []
    _unmute_at = 0.0
    time.sleep(0.35)
    # Default auf echten HDMI-Sink (falls WirePlumber noch Dummy wählt)
    try:
        r = subprocess.run(
            ["wpctl", "status"],
            env=_wayland_env(),
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        in_sinks = False
        for raw in (r.stdout or "").splitlines():
            s = raw.replace("│", " ").replace("├", " ").replace("└", " ").strip()
            if "Sinks:" in s:
                in_sinks = True
                continue
            if in_sinks and ("Sources:" in s or s.startswith("Filters")):
                break
            if not in_sinks:
                continue
            low = s.lower()
            if "dummy" in low or "null" in low:
                continue
            if "hdmi" in low or "digital stereo" in low or "internes audio" in low:
                num = "".join(ch for ch in s.split(".", 1)[0] if ch.isdigit())
                if num:
                    _run(["wpctl", "set-default", num], timeout=2.0)
                    print(f"Audio: Default-Sink → {num}", flush=True)
                    break
    except (OSError, subprocess.SubprocessError):
        pass
    _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], timeout=2.0)
    _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", _SINK_HEADROOM], timeout=2.0)


def wake_for_alarm() -> None:
    """Panel + HDMI-Audio sofort an (vor Weckton / Sound-Test)."""
    global _panel_off, _last_log, _defer_audio_restore
    _defer_audio_restore = False
    cancel_post_alarm_dim()
    if _panel_off:
        _wlopm(True)
        _panel_off = False
        _restore_portrait()
        msg = "Panel: an (Wecker)"
        if msg != _last_log:
            print(msg, flush=True)
            _last_log = msg
    ensure_hdmi_audio()


def _sound_test_active() -> bool:
    """True während Web/UI-Sound-Test (alarm/chime/tick) — nicht Nachtschlaf."""
    try:
        from . import alarm_cfg

        return bool(alarm_cfg.get_test_mode())
    except Exception:
        return False


def apply_power(pct: int) -> None:
    """At 0%: wlopm panel-off; silence HDMI audio first (less crackle)."""
    global _panel_off, _unmute_at, _last_log, _panel_audio_devs
    global _defer_audio_restore, _last_off_assert

    now = time.monotonic()
    if _unmute_at and now >= _unmute_at:
        _audio_restore_after_panel(_panel_audio_devs)
        _panel_audio_devs = []
        _unmute_at = 0.0

    # Sound-Test muss nachts trotz Panel-Aus / Sink-Mute hörbar bleiben.
    # Geplanter Stundenton/Tick bleibt über cn/tn=0 stumm — nur Test-Mode.
    if _sound_test_active():
        if (
            _panel_off
            or _panel_audio_devs
            or _unmute_at
            or _sink_muted_or_zero()
            or _default_sink_is_dummy()
        ):
            wake_for_alarm()
        return

    cfg = load()
    if not cfg.get("panel_power", True):
        if _panel_off:
            _wlopm(True)
            _panel_off = False
            _restore_portrait()
            _unmute_at = now + 0.8
        return

    want_off = int(pct) <= 0
    if want_off and not _panel_off:
        _defer_audio_restore = False
        _panel_audio_devs = _audio_silence_for_panel()
        if _wlopm(False):
            _panel_off = True
            _last_off_assert = now
            msg = "Panel: aus (Audio-Profil 0 + wlopm)"
            if msg != _last_log:
                print(msg, flush=True)
                _last_log = msg
    elif want_off and _panel_off:
        # Compositor/kanshi schaltet HDMI oft wieder an → Glimmen trotz Soft-Schwarz.
        # Deshalb wlopm --off periodisch nachdrücken.
        if now - _last_off_assert >= _OFF_REASSERT_S:
            _last_off_assert = now
            if _wlopm(False):
                msg = "Panel: aus (wlopm nachgedrückt)"
                if msg != _last_log:
                    print(msg, flush=True)
                    _last_log = msg
    elif (not want_off) and _panel_off:
        if _wlopm(True):
            _panel_off = False
            _restore_portrait()
            if _defer_audio_restore:
                msg = "Panel: an (Fade, Audio noch stumm)"
            else:
                _unmute_at = now + 1.0
                msg = "Panel: an (wlopm)"
            if msg != _last_log:
                print(msg, flush=True)
                _last_log = msg
