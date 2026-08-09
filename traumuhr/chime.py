"""Quarter-hour / hour chimes (ESP Wortuhr triggerChime port)."""
from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path

from . import alarm_cfg
from . import audio
from . import config
from . import netctl
from . import ntfy
from . import alarm_overlay

SOUNDS = config.VID_DIR.parent / "sounds"
CLOCK = SOUNDS / "clock"
EINFACH = CLOCK / "einfach"
WESTMINSTER = CLOCK / "westminster"

LANG_DIRS: dict[int, str] = {
    2: "de",
    3: "en",
    4: "es",
    5: "fr",
    6: "it",
    7: "nl",
    8: "jp",
    9: "ch",
    10: "ru",
    11: "ar",
    12: "heb",
    13: "yi",
    14: "eu",
    15: "gr",
    16: "tr",
    17: "pt",
    18: "sw",
    19: "dk",
    20: "fi",
    21: "cz",
    22: "pl",
    23: "at",
    24: "se",
    25: "no",
    26: "hu",
    27: "ro",
    28: "af",
    29: "zu",
    30: "ca",
    31: "esp",
    32: "kli",
    33: "la",
}

_last_chime_key: str | None = None
_last_alarm_key: str | None = None
_alarm_active_playback: bool = False
_alarm_ui: bool = False
_snooze_count: int = 0
_next_snooze_min: int = -1  # minutes since midnight; -1 = none
_last_snooze_fire_key: str | None = None
# Panel-Wake erzeugt oft Phantom-Touches → Alarm sofort wieder aus
_alarm_touch_after: float = 0.0
_ALARM_TOUCH_GRACE_S = 2.0
# Ununterbrochenes Klingeln → Auto-Aus (Schlummer setzt Timer neu)
_alarm_ring_since: float = 0.0
_ALARM_MAX_RING_S = 10 * 60.0


def alarm_ui_active() -> bool:
    return _alarm_ui


def display_keep_day() -> bool:
    """True: Display auf Tageshelligkeit halten (Alarm-UI oder Snooze-Wartezeit)."""
    return bool(_alarm_ui or _next_snooze_min >= 0)


def alarm_overlay_surface():
    return alarm_overlay.build_surface()


def handle_alarm_touch(y: int) -> None:
    if not _alarm_ui:
        return
    if time.monotonic() < _alarm_touch_after:
        print("Alarm: Touch ignoriert (Wake-Grace)", flush=True)
        return
    if alarm_overlay.hit_is_snooze(y):
        alarm_snooze()
    else:
        alarm_stop()


def alarm_stop() -> None:
    global _alarm_ui, _snooze_count, _next_snooze_min, _alarm_active_playback
    global _alarm_ring_since
    _alarm_ui = False
    _snooze_count = 0
    _next_snooze_min = -1
    _alarm_active_playback = False
    _alarm_ring_since = 0.0
    alarm_cfg.set_test_mode(None)
    audio.player.stop()
    print("Alarm: aus", flush=True)
    try:
        from . import sound_events

        sound_events.publish_stop(target="alarm")
    except Exception as e:
        print(f"Alarm: sound_events stop: {e}", flush=True)
    try:
        from . import brightness

        brightness.begin_post_alarm_dim()
    except Exception as e:
        print(f"Alarm: Nach-Fade Fehler: {e}", flush=True)


def alarm_snooze() -> None:
    global _alarm_ui, _snooze_count, _next_snooze_min, _alarm_active_playback
    global _alarm_ring_since
    if _snooze_count >= 3:
        alarm_stop()
        return
    _snooze_count += 1
    now = datetime.now()
    _next_snooze_min = (now.hour * 60 + now.minute + 5) % 1440
    _alarm_ui = False
    _alarm_active_playback = False
    _alarm_ring_since = 0.0
    alarm_cfg.set_test_mode(None)
    audio.player.stop()
    try:
        from . import sound_events

        sound_events.publish_stop(target="alarm")
    except Exception as e:
        print(f"Alarm: sound_events snooze: {e}", flush=True)
    try:
        from . import brightness

        brightness.cancel_post_alarm_dim()
    except Exception:
        pass
    hh, mm = divmod(_next_snooze_min, 60)
    print(f"Alarm: Schlummer #{_snooze_count} → {hh:02d}:{mm:02d}", flush=True)


def _send_alarm_ntfy() -> None:
    cfg = ntfy.load()
    if not cfg.get("act") or not cfg.get("topic"):
        return
    ip = ""
    try:
        ip = netctl.sta_ip() or ""
    except Exception:
        ip = ""
    if not ip:
        ok, msg = ntfy.send("Weckeralarm", title="Traumuhr")
        print(f"Alarm ntfy (ohne Actions): {ok} {msg}", flush=True)
        return
    # App lauscht auf BACKEND_WEB_PORT (8080); :80 nur mit Portal-NAT
    port = int(getattr(netctl, "BACKEND_WEB_PORT", 8080) or 8080)
    base = f"http://{ip}:{port}/api/alarmAction"
    parts: list[str] = []
    if _snooze_count < 3:
        parts.append(
            f"http, Schlummer (5 Min), {base}?cmd=snooze, clear=true"
        )
    parts.append(f"http, Alarm Aus, {base}?cmd=stop, clear=true")
    actions = "; ".join(parts)
    ok, msg = ntfy.send("Weckeralarm", title="Traumuhr", actions=actions)
    print(f"Alarm ntfy: {ok} {msg} actions→{base}", flush=True)


def find_by_prefix(directory: Path, prefix: str) -> Path | None:
    if not directory.is_dir():
        return None
    pref = str(prefix)
    # Prefer WAV (Audacity masters) over MP3 when both exist.
    exts = (".wav", ".mp3")
    cands = sorted(
        p
        for p in directory.iterdir()
        if p.is_file()
        and p.name.lower().endswith(exts)
        and p.name.startswith(pref)
    )
    if not cands:
        return None
    wavs = [p for p in cands if p.suffix.lower() == ".wav"]
    return wavs[0] if wavs else cands[0]

def _h12(h: int) -> int:
    x = h % 12
    return 12 if x == 0 else x


def build_chime_paths(h: int, m: int, cmm: int, sv: int = 0) -> list[Path]:
    """Resolve MP3 queue for hour h and minute m (0/15/30/45)."""
    m = (m // 15) * 15
    active = int(cmm)
    # 99/100 reserved; without speech packs fall back to einfach/westminster
    if active == 99:
        active = 0
    if active == 100:
        active = 0
    if active >= 2 and active <= 33:
        # speech packs not present yet → skip silently unless dir exists
        folder = CLOCK / LANG_DIRS.get(active, "")
        if not folder.is_dir():
            print(f"Chime: Sprachordner fehlt ({folder.name}), Skip", flush=True)
            return []
        h12 = _h12(h)
        h_idx = 0 if h12 == 12 else h12
        b_idx = (h_idx * 4) + (m // 15) + 1
        if active == 2 and int(sv) == 1:
            if m == 15:
                b_idx = 49 + h_idx * 2
            elif m == 45:
                b_idx = 50 + h_idx * 2
        p = find_by_prefix(folder, f"{b_idx:03d}")
        return [p] if p else []

    paths: list[Path] = []
    h12 = _h12(h)

    if active == 1:
        # Westminster
        if m == 15:
            p = find_by_prefix(WESTMINSTER, "001")
            if p:
                paths.append(p)
        elif m == 30:
            p = find_by_prefix(WESTMINSTER, "002")
            if p:
                paths.append(p)
        elif m == 45:
            p = find_by_prefix(WESTMINSTER, "003")
            if p:
                paths.append(p)
        else:  # :00
            p = find_by_prefix(WESTMINSTER, "004")
            if p:
                paths.append(p)
            gong = find_by_prefix(WESTMINSTER, "005")
            if gong:
                paths.extend([gong] * h12)
        return paths

    # Modus 0: Einfach (Ding) — 1/2/3/4× 001 je Viertelstunde, kein Stunden-Zählen
    ding = find_by_prefix(EINFACH, "001")
    if not ding:
        print("Chime: einfach/001* fehlt", flush=True)
        return []
    if m == 15:
        n = 1
    elif m == 30:
        n = 2
    elif m == 45:
        n = 3
    else:
        n = 4
    paths.extend([ding] * n)
    return paths

def trigger_chime(
    h: int,
    m: int,
    *,
    cfg: dict | None = None,
    volume: float | None = None,
) -> bool:
    cfg = cfg or alarm_cfg.load()
    cmm = int(cfg.get("cmm", 0))
    sv = int(cfg.get("sv", 0))
    paths = build_chime_paths(h, m, cmm, sv)
    if not paths:
        return False
    if volume is None:
        volume = alarm_cfg.pct_to_gain(cfg.get("cv", 10))
    audio.player.play_queue(paths, volume=volume)
    try:
        from . import sound_events

        sound_events.publish_chime(
            h=h, m=m, cmm=cmm, sv=sv, count=len(paths), vol=float(volume)
        )
    except Exception as e:
        print(f"Chime: sound_events: {e}", flush=True)
    return True


def _wake_audio_for_test() -> None:
    """Panel/HDMI/Sink an — sonst ist Nacht-Test (Profil 0 / mute) unhörbar."""
    try:
        from . import brightness

        brightness.wake_for_alarm()
    except Exception as e:
        print(f"Chime: Test-Wake Fehler: {e}", flush=True)


def trigger_test_chime() -> bool:
    now = datetime.now()
    last_q = (now.minute // 15) * 15
    # Test always uses day volume (cv), ignores night mute (cn) + panel silence
    _wake_audio_for_test()
    alarm_cfg.set_test_mode("chime")
    return trigger_chime(now.hour, last_q)


def test_chime_paths(*, cfg: dict | None = None) -> list[Path]:
    """Same queue as Stunden-Test (browser + Pi)."""
    cfg = cfg or alarm_cfg.load()
    now = datetime.now()
    last_q = (now.minute // 15) * 15
    return build_chime_paths(
        now.hour, last_q, int(cfg.get("cmm", 0)), int(cfg.get("sv", 0))
    )


def test_alarm_path(*, cfg: dict | None = None) -> Path | None:
    """Same file as Wecker-Test (browser + Pi)."""
    cfg = cfg or alarm_cfg.load()
    return alarm_cfg.resolve_alarm_path(int(cfg.get("ak", 0)))


def trigger_test_alarm(*, cfg: dict | None = None, overlay: bool = True) -> bool:
    return trigger_alarm(cfg=cfg, is_test=True, show_overlay=overlay)


def trigger_alarm(
    *,
    cfg: dict | None = None,
    is_test: bool = False,
    from_snooze: bool = False,
    show_overlay: bool | None = None,
) -> bool:
    """Play selected (or random) wake tone. Real alarm: loop + overlay + ntfy."""
    global _alarm_active_playback, _alarm_ui, _snooze_count, _alarm_touch_after
    global _alarm_ring_since
    cfg = cfg or alarm_cfg.load()
    path = alarm_cfg.resolve_alarm_path(int(cfg.get("ak", 0)))
    if not path:
        print("Alarm: kein Weckton in alarmsounds/", flush=True)
        return False
    vol = alarm_cfg.pct_to_gain(cfg.get("av", 10))
    use_overlay = (not is_test) if show_overlay is None else bool(show_overlay)

    # Panel/HDMI zuerst — sonst spielt pygame auf Dummy (unhörbar)
    try:
        from . import brightness

        brightness.cancel_post_alarm_dim()
        brightness.wake_for_alarm()
    except Exception as e:
        print(f"Alarm: Panel-Wake Fehler: {e}", flush=True)

    _alarm_touch_after = time.monotonic() + _ALARM_TOUCH_GRACE_S

    if is_test:
        # Preview: optional overlay; settings UI uses overlay=False
        _alarm_active_playback = use_overlay
        _alarm_ui = use_overlay
        _alarm_ring_since = 0.0
        alarm_cfg.set_test_mode("alarm")
        audio.player.play_queue([path], volume=vol, loop=use_overlay)
        print(f"Alarm: test {path.name} overlay={use_overlay}", flush=True)
        try:
            from . import sound_events

            sound_events.publish_alarm(
                vol=float(vol), loop=bool(use_overlay), ak=int(cfg.get("ak", 0))
            )
        except Exception as e:
            print(f"Alarm: sound_events: {e}", flush=True)
        return True

    if not from_snooze:
        _snooze_count = 0
    _alarm_active_playback = True
    _alarm_ui = True
    _alarm_ring_since = time.monotonic()
    alarm_cfg.set_test_mode("alarm")
    audio.player.play_queue([path], volume=vol, loop=True)
    print(f"Alarm: play {path.name} (snooze={from_snooze})", flush=True)
    try:
        from . import sound_events

        sound_events.publish_alarm(
            vol=float(vol), loop=True, ak=int(cfg.get("ak", 0))
        )
    except Exception as e:
        print(f"Alarm: sound_events: {e}", flush=True)
    # ntfy nicht blockierend — sonst verzögert sich der Ton
    threading.Thread(target=_send_alarm_ntfy, daemon=True).start()
    return True


def stop_chime() -> None:
    """Stop chime/test audio; real alarm UI uses alarm_stop()."""
    global _alarm_active_playback
    if _alarm_ui:
        alarm_stop()
        return
    audio.player.stop()
    _alarm_active_playback = False
    alarm_cfg.set_test_mode(None)
    try:
        from . import sound_events

        sound_events.publish_stop(target="chime")
    except Exception as e:
        print(f"Chime: sound_events stop: {e}", flush=True)


def apply_live_volume() -> None:
    """Web-Slider → pygame im Display-Prozess (jeder Frame ok)."""
    lv = alarm_cfg.take_live_volume()
    if not lv:
        return
    mode = alarm_cfg.get_test_mode()
    if mode == "alarm" or _alarm_active_playback:
        audio.player.set_volume(alarm_cfg.pct_to_gain(lv["av"]))
    elif mode == "chime":
        audio.player.set_volume(alarm_cfg.pct_to_gain(lv["cv"]))
    # Tick nutzt eigenen Channel — Live-% immer setzen (wirkt nur während Tick-Test)
    from . import tick as tick_mod

    tick_mod.set_live_volume_pct(lv["tv"])


def tick(now: datetime | None = None) -> None:
    """Call ~1×/s from app loop: schedule + web test commands."""
    global _last_chime_key, _last_alarm_key, _last_snooze_fire_key, _next_snooze_min
    apply_live_volume()
    for cmd in alarm_cfg.take_cmds():
        if cmd == "testChimeStart":
            from . import tick as tick_mod

            # Immer andere Tests hart beenden — sonst bleibt z.B. Wecker-Musik
            # auf dem Music-Channel und überdeckt den Stundenton.
            tick_mod.stop_test()
            stop_chime()
            trigger_test_chime()
        elif cmd == "testChimeStop":
            stop_chime()
        elif cmd == "testAlarmStart":
            from . import tick as tick_mod

            tick_mod.stop_test()
            stop_chime()
            # Web/Sounds: Ton-Vorschau ohne Overlay (wie On-Device-Test)
            # set_test_mode vor Wake, damit apply_power nicht sofort wieder stummschaltet
            alarm_cfg.set_test_mode("alarm")
            _wake_audio_for_test()
            trigger_test_alarm(overlay=False)
        elif cmd == "testAlarmStop":
            stop_chime()
        elif cmd == "testTickStart":
            from . import tick as tick_mod

            # Kritisch: Tick nutzt Channel 1 — stoppt Music/Wecker NICHT von allein.
            # Ohne Stop hört man weiter den Wecksound und denkt Pendel spiele Alarm.
            stop_chime()
            alarm_cfg.set_test_mode("tick")
            _wake_audio_for_test()
            tick_mod.set_test(10.0)
        elif cmd == "testTickStop":
            from . import tick as tick_mod

            alarm_cfg.set_test_mode(None)
            tick_mod.stop_test()
        elif cmd == "testStopAll":
            from . import tick as tick_mod

            stop_chime()
            tick_mod.stop_test()
            alarm_cfg.set_test_mode(None)
            try:
                from . import sound_events

                sound_events.publish_stop(target="all")
            except Exception:
                pass
        elif cmd == "alarmStop":
            alarm_stop()
        elif cmd == "alarmSnooze":
            alarm_snooze()

    # Tick-Test endet zeitgesteuert (nicht über music.busy)
    mode = alarm_cfg.get_test_mode()
    if mode == "tick":
        from . import tick as tick_mod

        if not tick_mod.test_active():
            alarm_cfg.set_test_mode(None)
            mode = None
    elif mode and not audio.player.busy and not _alarm_active_playback:
        alarm_cfg.set_test_mode(None)
        mode = None

    # Status für Web-UI (/api/audioStatus) — Playback läuft nur im Display-Prozess
    if mode == "tick":
        from . import tick as tick_mod

        alarm_cfg.publish_test_status(busy=tick_mod.test_active(), mode=mode)
    elif mode:
        alarm_cfg.publish_test_status(
            busy=bool(audio.player.busy or _alarm_active_playback),
            mode=mode,
        )
    else:
        alarm_cfg.publish_test_status(busy=False, mode=None)

    # Ununterbrochenes Klingeln → Auto-Aus (Schlummer setzt _alarm_ring_since neu)
    if (
        _alarm_ui
        and _alarm_ring_since > 0
        and (time.monotonic() - _alarm_ring_since) >= _ALARM_MAX_RING_S
    ):
        print("Alarm: Auto-Aus nach 10 Min ununterbrochen", flush=True)
        alarm_stop()

    now = now or datetime.now()
    cfg = alarm_cfg.load()

    # --- Snooze re-fire ---
    if _next_snooze_min >= 0 and not _alarm_ui:
        cur_m = now.hour * 60 + now.minute
        skey = now.strftime("%Y-%m-%d %H:%M")
        if cur_m == _next_snooze_min and skey != _last_snooze_fire_key:
            _last_snooze_fire_key = skey
            _next_snooze_min = -1
            print("Alarm: Schlummer vorbei → erneut", flush=True)
            trigger_alarm(cfg=cfg, is_test=False, from_snooze=True)

    # --- Wecker (ESP: aa + ad bitmask + times[day]) ---
    if int(cfg.get("aa", 0)) == 1 and not _alarm_ui:
        ad = int(cfg.get("ad", 0))
        day = int(now.weekday())  # Mon=0 … Sun=6 (wie Web-UI)
        if (ad >> day) & 1:
            times = cfg.get("times") or ["07:00"] * 7
            want = str(times[day] if day < len(times) else "07:00")
            cur = f"{now.hour:02d}:{now.minute:02d}"
            akey = now.strftime("%Y-%m-%d %H:%M")
            if cur == want and akey != _last_alarm_key:
                _last_alarm_key = akey
                print(f"Alarm: ausgelöst {cur} (Tag {day})", flush=True)
                trigger_alarm(cfg=cfg, is_test=False)

    # --- Stundenton (eigene Zeiteinstellung cf/ct/cn — nicht Display) ---
    if int(cfg.get("ca", 0)) != 1:
        return
    if now.minute % 15 != 0:
        return
    ckey = now.strftime("%Y-%m-%d %H:%M")
    if ckey == _last_chime_key:
        return
    # Wecker hat Vorfahrt in derselben Minute
    if _alarm_active_playback or _alarm_ui or ckey == _last_alarm_key:
        _last_chime_key = ckey
        print("Chime: übersprungen (Wecker Vorfahrt)", flush=True)
        return
    vol_pct = alarm_cfg.chime_volume_pct(cfg, now)
    if vol_pct is None:
        _last_chime_key = ckey
        print("Chime: übersprungen (Nacht, cn=0)", flush=True)
        return
    _last_chime_key = ckey
    trigger_chime(
        now.hour,
        now.minute,
        cfg=cfg,
        volume=alarm_cfg.pct_to_gain(vol_pct),
    )
