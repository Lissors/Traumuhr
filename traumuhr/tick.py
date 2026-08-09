"""Third audio layer: tick/tock synced to pendulum amplitude extremes."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol

import pygame

from . import alarm_cfg
from . import audio
from . import chime
from . import config

TICK_DIR = config.VID_DIR.parent / "sounds" / "tick"
TICK_WAV = TICK_DIR / "Tick.wav"
TOCK_WAV = TICK_DIR / "Tock.wav"

# Pendulum: angle = amp * sin(2π·phase) → right max @0.25, left max @0.75
# Lead: ~120 ms vor dem Extrem (phasenrelativ zur Periode)
_PHASE_LEAD = 0.12 / max(0.05, float(config.PEND_PERIOD_S))
_PHASE_RIGHT = 0.25 - _PHASE_LEAD  # Tick
_PHASE_LEFT = 0.75 - _PHASE_LEAD  # Tock

_last_phase: float | None = None
_tick_snd: pygame.mixer.Sound | None = None
_tock_snd: pygame.mixer.Sound | None = None
_loaded_for_init = False
_channel: pygame.mixer.Channel | None = None
_test_until = 0.0
_warned_missing = False
_live_tv: int | None = None


class _HasPhase(Protocol):
    def phase(self) -> float: ...


def invalidate() -> None:
    """Drop Sound handles after mixer quit/re-init (panel power cycle)."""
    global _tick_snd, _tock_snd, _loaded_for_init, _channel, _last_phase
    _tick_snd = None
    _tock_snd = None
    _loaded_for_init = False
    _channel = None
    _last_phase = None


def paths() -> tuple[Path, Path]:
    return TICK_WAV, TOCK_WAV


def set_test(seconds: float = 8.0) -> None:
    """Force a short audible preview (ignores ta/window / night tn).

    Plays one Tick immediately so the preview is audible even mid-swing;
    further Tick/Tock follow pendulum extrema while _test_until is active.
    """
    global _test_until, _last_phase
    import time

    # Nacht: Panel-Aus schaltet HDMI-Profil/Sink stumm — Test muss trotzdem durchkommen.
    try:
        from . import brightness

        brightness.wake_for_alarm()
    except Exception as e:
        print(f"Tick: Test-Wake Fehler: {e}", flush=True)

    _test_until = time.monotonic() + max(0.5, float(seconds))
    _last_phase = None  # avoid double-fire on next pump edge
    cfg = alarm_cfg.load()
    vol_pct = max(0, min(100, int(cfg.get("tv", 5))))
    if _live_tv is not None:
        vol_pct = _live_tv
    if vol_pct <= 0:
        return
    if not _ensure_loaded():
        return
    assert _tick_snd is not None
    _play(_tick_snd, vol_pct)
    print("Tick: test start", flush=True)

def stop_test() -> None:
    global _test_until, _live_tv
    _test_until = 0.0
    _live_tv = None
    if _channel is not None:
        try:
            _channel.stop()
        except pygame.error:
            pass


def test_active() -> bool:
    """True while forced tick preview is running."""
    import time

    return time.monotonic() < _test_until


def _ensure_loaded() -> bool:
    global _tick_snd, _tock_snd, _loaded_for_init, _channel, _warned_missing
    audio.player.init()
    if not audio.player.ready:
        return False
    if _loaded_for_init and _tick_snd is not None and _tock_snd is not None:
        return True
    if not TICK_WAV.is_file() or not TOCK_WAV.is_file():
        if not _warned_missing:
            print(
                f"Tick: Dateien fehlen ({TICK_WAV.name}/{TOCK_WAV.name})",
                flush=True,
            )
            _warned_missing = True
        return False
    try:
        _tick_snd = pygame.mixer.Sound(str(TICK_WAV))
        _tock_snd = pygame.mixer.Sound(str(TOCK_WAV))
        _channel = pygame.mixer.Channel(1)
        _loaded_for_init = True
        return True
    except pygame.error as e:
        print(f"Tick: Laden fehlgeschlagen: {e}", flush=True)
        invalidate()
        return False


def _crossed(prev: float, cur: float, mark: float) -> bool:
    """True if phase advanced across mark (handles wrap 1→0)."""
    if cur >= prev:
        return prev < mark <= cur
    return prev < mark or mark <= cur


def _should_play(cfg: dict, now: datetime, *, testing: bool) -> int | None:
    """Return volume % or None to skip."""
    if testing:
        return max(0, min(100, int(cfg.get("tv", 5))))
    vol = alarm_cfg.tick_volume_pct(cfg, now)
    if vol is None or vol <= 0:
        return None
    if int(cfg.get("td", 1)) == 1:
        try:
            from . import brightness

            if brightness.panel_is_off():
                return None
        except Exception:
            pass
    if chime.alarm_ui_active() or chime.display_keep_day():
        return None
    if audio.player.busy:
        return None
    return vol


def set_live_volume_pct(tv: int) -> None:
    """Web-Slider während Tick-Test (Hörkurve beim Abspielen)."""
    global _live_tv
    try:
        _live_tv = max(0, min(100, int(tv)))
    except (TypeError, ValueError):
        _live_tv = None


def _play(snd: pygame.mixer.Sound, vol_pct: int, *, which: str = "tick") -> None:
    global _channel
    assert _channel is not None
    try:
        gain = alarm_cfg.pct_to_gain(vol_pct)
        if gain <= 0.0:
            return
        # Sample-scale: SDL_mixer set_volume is only 0..128 — sub-~0.8% mutes.
        scaled = alarm_cfg.make_scaled_sound(snd, gain)
        play = scaled if scaled is not None else snd
        if scaled is None:
            play.set_volume(min(1.0, max(gain, 1.0 / 128.0)))
        else:
            play.set_volume(1.0)
        _channel.play(play)
        try:
            from . import sound_events

            sound_events.publish_tick(which=which, vol=gain)
        except Exception as e:
            print(f"Tick: sound_events: {e}", flush=True)
    except pygame.error as e:
        print(f"Tick: play fehlgeschlagen: {e}", flush=True)
        invalidate()


def pump(pend: _HasPhase | None = None, now: datetime | None = None) -> None:
    """Call each frame; Tick at right extreme, Tock at left (period/2 apart)."""
    global _last_phase

    import time

    if pend is None:
        return

    ph = float(pend.phase()) % 1.0
    prev = _last_phase
    _last_phase = ph
    if prev is None:
        return

    hit_right = _crossed(prev, ph, _PHASE_RIGHT)
    hit_left = _crossed(prev, ph, _PHASE_LEFT)
    if not hit_right and not hit_left:
        return

    testing = time.monotonic() < _test_until
    cfg = alarm_cfg.load()
    vol_pct = _should_play(cfg, now or datetime.now(), testing=testing)
    if vol_pct is None:
        return
    if testing and _live_tv is not None:
        vol_pct = _live_tv
    if not _ensure_loaded():
        return
    assert _tick_snd is not None and _tock_snd is not None

    # Prefer the mark we actually crossed this frame (almost never both)
    if hit_right:
        _play(_tick_snd, vol_pct, which="tick")
    if hit_left:
        _play(_tock_snd, vol_pct, which="tock")
