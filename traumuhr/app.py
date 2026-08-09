"""Fullscreen Traumuhr app for Raspberry Pi (portrait 600×1024)."""
from __future__ import annotations

import argparse
import os
import socket
import sys
from pathlib import Path

import pygame

from . import brightness
from . import chime
from . import config
from . import netctl
from . import perf
from . import preview
from . import settings_ui
from . import state
from . import themes
from . import audio
from .dial import draw_hands, draw_numerals
from .passpartout import build_passpartout
from .pendulum import Pendulum
from .video import DialVideo
from .web import start_background


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Traumuhr (Raspberry Pi)")
    p.add_argument(
        "--video",
        type=Path,
        default=None,
        help="MP4 for dial (default: from web state / assets/vid)",
    )
    p.add_argument(
        "--windowed",
        action="store_true",
        help="Windowed debug (default: fullscreen)",
    )
    p.add_argument(
        "--no-web",
        action="store_true",
        help="Do not start the control web UI on :8080",
    )
    p.add_argument("--web-port", type=int, default=8080)
    return p.parse_args(argv)


def _apply_content(
    video: DialVideo,
    pend: Pendulum,
    active_id: str,
) -> dict:
    theme_rgb = themes.theme_rgb(themes.get_theme(active_id))
    pend.apply_theme(
        bob=theme_rgb["bob"],
        rod=theme_rgb["rod"],
        pend_bg=theme_rgb["pend_bg"],
    )
    if state.is_pur(active_id):
        video.set_blank(theme_rgb["dial_bg"])
    else:
        video.reload(config.VID_DIR / active_id)
    return theme_rgb


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _video_xy() -> tuple[int, int]:
    """Top-left of VIDEO_SIZE square centered on upper cutout."""
    vd = int(config.VIDEO_SIZE)
    cx, cy = config.PASSEPARTOUT_TOP_C
    return (int(round(cx - vd * 0.5)), int(round(cy - vd * 0.5)))


def _pend_blit_rect() -> pygame.Rect:
    """Screen rect covering the pendulum field (clamped to panel)."""
    x = max(0, int(config.PEND_X))
    y = max(0, int(config.PEND_Y))
    w = min(config.SCREEN_W - x, int(config.PEND_W + abs(min(0, config.PEND_X))))
    h = min(config.SCREEN_H - y, int(config.PEND_H))
    return pygame.Rect(x, y, max(1, w), max(1, h))


def _snapshot_pendulum(screen: pygame.Surface) -> pygame.Surface | None:
    """Copy of the current pendulum field (for crossfades with the dial)."""
    try:
        r = _pend_blit_rect()
        return screen.subsurface(r).copy().convert()
    except Exception:
        return None


def _paint_clock(
    screen: pygame.Surface,
    video: DialVideo,
    pend: Pendulum,
    theme_rgb: dict,
    matte: pygame.Surface | None,
    xfade_old: pygame.Surface | None,
    xfade_pend_old: pygame.Surface | None,
    xfade_t: float,
) -> None:
    """Blit dial/pendulum/matte from config geometry."""
    vd = int(config.VIDEO_SIZE)
    vxy = _video_xy()
    center = config.PASSEPARTOUT_TOP_C
    fade_a = int(round(255 * (1.0 - _ease(xfade_t))))
    video.set_out_size(vd)
    screen.fill((0, 0, 0))
    video.blit(screen, vxy)
    if xfade_old is not None and fade_a > 0:
        old = xfade_old
        if old.get_size() != (vd, vd):
            old = pygame.transform.smoothscale(old, (vd, vd))
        old.set_alpha(fade_a)
        screen.blit(old, vxy)
    if theme_rgb.get("numerals"):
        draw_numerals(screen, theme_rgb["hand"], center=center)
    # New pendulum first, then old field fading out (same timing as dial)
    pend.draw(screen)
    if xfade_pend_old is not None and fade_a > 0:
        old_p = xfade_pend_old
        old_p.set_alpha(fade_a)
        screen.blit(old_p, _pend_blit_rect().topleft)
    draw_hands(screen, hand_color=theme_rgb["hand"], center=center)
    if matte is not None:
        screen.blit(matte, (0, 0))


# Horizontal swipe on dial/panel → next/prev video (wrap last↔first)
_SWIPE_MIN_X = 70
_SWIPE_MAX_Y = 90


def _make_ap_banner() -> pygame.Surface:
    """On-screen ESP-style setup hint while Traumuhr AP is up."""
    h = 130
    banner = pygame.Surface((config.SCREEN_W, h), pygame.SRCALPHA)
    banner.fill((20, 16, 0, 210))
    pygame.draw.rect(banner, (240, 200, 80), banner.get_rect(), 2)
    try:
        title = pygame.font.SysFont("dejavusans", 30, bold=True)
        body = pygame.font.SysFont("dejavusans", 22)
    except Exception:
        title = pygame.font.Font(None, 34)
        body = pygame.font.Font(None, 26)
    lines = [
        (title, "Setup-Modus", (255, 220, 100)),
        (body, "WLAN: Traumuhr", (255, 255, 255)),
        (body, "http://192.168.4.1", (170, 210, 255)),
        (body, "SSID + Passwort im Browser", (230, 230, 220)),
    ]
    y = 10
    for font, text, col in lines:
        surf = font.render(text, True, col)
        banner.blit(surf, ((config.SCREEN_W - surf.get_width()) // 2, y))
        y += surf.get_height() + 4
    return banner


def run(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    os.environ.setdefault("SDL_VIDEODRIVER", "wayland")

    if args.video is not None and args.video.is_file():
        state.set_video(args.video.name)

    # Manuelle Uhr aus AP-Setup: AP darf bleiben, Setup-Banner aber weg.
    suppress_ap_banner = False
    try:
        keep_ap = Path(
            os.environ.get("TRAUM_KEEP_AP_FLAG", "/run/user/1000/traum-boot-keep-ap")
        )
        if keep_ap.is_file():
            try:
                keep_ap.unlink(missing_ok=True)  # type: ignore[call-arg]
            except TypeError:
                try:
                    keep_ap.unlink()
                except FileNotFoundError:
                    pass
            except Exception:
                pass
            if not netctl.ap_active():
                netctl.start_ap()
            net_mode = "ap"
            suppress_ap_banner = True
        else:
            net_mode = netctl.ensure_network()
        st = netctl.get_status()
        print(
            f"Netz: {net_mode} "
            f"sta={st.get('sta_active')} ip={st.get('sta_ip') or '-'} "
            f"ssid={st.get('sta_name')}",
            flush=True,
        )
    except Exception as e:
        print(f"Netz-Warnung: {e}", flush=True)

    httpd = None
    web_owned = False
    if not args.no_web:
        os.environ["TRAUMUHR_WEB_PORT"] = str(args.web_port)
        # Immer-an run_web.py kann :8080 schon halten — nicht doppelt starten
        port_busy = False
        try:
            with socket.create_connection(("127.0.0.1", args.web_port), timeout=0.3):
                port_busy = True
        except OSError:
            port_busy = False
        if port_busy:
            print(
                f"Traumuhr Web: bereits aktiv (:{args.web_port}, always-on)",
                flush=True,
            )
        else:
            try:
                httpd = start_background(port=args.web_port)
                web_owned = True
                print(
                    f"Traumuhr Web: http://0.0.0.0/  (backend :{args.web_port})",
                    flush=True,
                )
            except OSError as e:
                # z.B. Accept-Queue voll: Probe scheitert, Bind trotzdem EADDRINUSE
                print(
                    f"Traumuhr Web: Start übersprungen (:{args.web_port}): {e}",
                    flush=True,
                )
                httpd = None
                web_owned = False
        try:
            netctl.ensure_portal(args.web_port)
        except Exception as e:
            print(f"Portal-Warnung: {e}", flush=True)

    pygame.init()
    pygame.display.set_caption(config.WINDOW_TITLE)
    flags = 0 if args.windowed else pygame.FULLSCREEN
    try:
        screen = pygame.display.set_mode(
            (config.SCREEN_W, config.SCREEN_H), flags
        )
    except pygame.error:
        os.environ["SDL_VIDEODRIVER"] = "x11"
        pygame.display.quit()
        pygame.display.init()
        screen = pygame.display.set_mode(
            (config.SCREEN_W, config.SCREEN_H), flags
        )
    # kiosk: never show a mouse pointer over the dial
    pygame.mouse.set_visible(False)
    try:
        pygame.event.set_grab(False)
    except pygame.error:
        pass

    audio.player.init()
    try:
        # Nach Reboot oft nur 100% Sink — Uhr braucht denselben 200%-Headroom
        # wie Multimedia, sonst wirken Tick/Gong plötzlich „kaputt leise“.
        brightness.ensure_hdmi_audio()
    except Exception as e:
        print(f"Audio-Restore: {e}", flush=True)

    clock = pygame.time.Clock()
    active_id, vmode = state.resolve_active()
    video = DialVideo(None)
    pend = Pendulum()
    theme_rgb = _apply_content(video, pend, active_id)
    video.set_out_size(int(config.VIDEO_SIZE))
    matte = build_passpartout() if config.PASSEPARTOUT else None
    dim = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
    running = True
    last_state_check = 0.0
    last_chime_tick = 0.0
    known_active = active_id
    known_mode = vmode
    known_theme_rev = themes.load_all().get("updated", 0.0)
    known_bright_rev = -1.0
    bright_pct = float(brightness.current_pct())
    last_bright_log = -1
    # boot: wake panel, then fade in from black
    if bright_pct > 0:
        brightness.apply_power(100)
    start_t = 0.0
    start_done = config.FADE_START_S <= 1e-3

    # true video + pendulum crossfade: old over new, 0→1
    xfade_old: pygame.Surface | None = None
    xfade_pend_old: pygame.Surface | None = None
    xfade_t = 1.0
    swipe_origin: tuple[int, int] | None = None
    try:
        ap_mode = netctl.ap_active()
    except Exception:
        ap_mode = False
    ap_banner = _make_ap_banner()

    while running:
        dt = clock.tick(config.TARGET_FPS) / 1000.0
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN and ev.key in (
                pygame.K_ESCAPE,
                pygame.K_q,
            ):
                if settings_ui.ui.active():
                    settings_ui.ui.close(save=False)
                else:
                    running = False
            elif ev.type in (
                pygame.MOUSEBUTTONDOWN,
                getattr(pygame, "FINGERDOWN", -1),
            ):
                # Prefer mouse pos when both fire; finger is normalized 0..1
                if ev.type == pygame.MOUSEBUTTONDOWN:
                    x, y = int(ev.pos[0]), int(ev.pos[1])
                else:
                    x = int(round(float(ev.x) * config.SCREEN_W))
                    y = int(round(float(ev.y) * config.SCREEN_H))
                x = max(0, min(config.SCREEN_W - 1, x))
                y = max(0, min(config.SCREEN_H - 1, y))
                if chime.alarm_ui_active():
                    swipe_origin = None
                    chime.handle_alarm_touch(y)
                else:
                    settings_ui.ui.handle_down(x, y)
                    if settings_ui.ui.active():
                        swipe_origin = None
                    else:
                        swipe_origin = (x, y)
            elif ev.type in (
                pygame.MOUSEBUTTONUP,
                getattr(pygame, "FINGERUP", -1),
            ):
                if ev.type == pygame.MOUSEBUTTONUP:
                    x, y = int(ev.pos[0]), int(ev.pos[1])
                else:
                    x = int(round(float(ev.x) * config.SCREEN_W))
                    y = int(round(float(ev.y) * config.SCREEN_H))
                x = max(0, min(config.SCREEN_W - 1, x))
                y = max(0, min(config.SCREEN_H - 1, y))
                if chime.alarm_ui_active():
                    swipe_origin = None
                elif swipe_origin is not None and not settings_ui.ui.active():
                    dx = x - swipe_origin[0]
                    dy = y - swipe_origin[1]
                    swipe_origin = None
                    if (
                        abs(dx) >= _SWIPE_MIN_X
                        and abs(dy) <= _SWIPE_MAX_Y
                        and abs(dx) > abs(dy)
                    ):
                        # links = nächstes, rechts = vorheriges; Wrap Ende↔Anfang
                        delta = 1 if dx < 0 else -1
                        try:
                            nxt = state.step_video(delta)
                        except Exception as e:
                            print(f"Swipe-Video: {e}", flush=True)
                            nxt = None
                        if nxt is not None:
                            settings_ui.ui.cancel_pending_tap()
                            last_state_check = 999.0
                            print(
                                f"Swipe: {'→' if delta > 0 else '←'} {nxt}",
                                flush=True,
                            )
                    else:
                        settings_ui.ui.handle_up(x, y)
                else:
                    swipe_origin = None
                    if not chime.alarm_ui_active():
                        settings_ui.ui.handle_up(x, y)

        last_state_check += dt
        last_chime_tick += dt
        settings_ui.ui.tick(dt)
        if settings_ui.ui.want_hub():
            print("Traumuhr: beende → Auswahlmenü", flush=True)
            running = False
            # spezieller Exit-Code für Hub-Launcher (pi_kiosk / menu.py)
            video.close()
            if web_owned and httpd is not None:
                httpd.shutdown()
            pygame.quit()
            return 10
        if last_chime_tick >= 1.0:
            last_chime_tick = 0.0
            try:
                chime.tick()
            except Exception as e:
                print(f"Chime: {e}", flush=True)
        try:
            chime.apply_live_volume()
        except Exception:
            pass
        try:
            from . import tick as tick_mod

            tick_mod.pump(pend)
        except Exception as e:
            print(f"Tick: {e}", flush=True)
        audio.player.pump()

        if last_state_check >= 0.5:
            last_state_check = 0.0
            try:
                ap_mode = netctl.ap_active()
            except Exception:
                ap_mode = False
            cur_id, cur_mode = state.resolve_active()
            rev = themes.load_all().get("updated", 0.0)
            changed = (
                cur_id != known_active
                or cur_mode != known_mode
                or rev != known_theme_rev
            )
            if changed:
                snap = video.snapshot()
                pend_snap = _snapshot_pendulum(screen)
                known_active = cur_id
                known_mode = cur_mode
                known_theme_rev = rev
                theme_rgb = _apply_content(video, pend, known_active)
                if config.FADE_VIDEO_S > 1e-3 and (
                    snap is not None or pend_snap is not None
                ):
                    xfade_old = snap.convert() if snap is not None else None
                    xfade_pend_old = pend_snap
                    xfade_t = 0.0
                else:
                    xfade_old = None
                    xfade_pend_old = None
                    xfade_t = 1.0
                print(
                    f"Video: {known_active} mode={known_mode} "
                    f"theme={theme_rgb['nick']}",
                    flush=True,
                )

            bcfg = brightness.load()
            brev = float(bcfg.get("updated", 0) or 0)  # type: ignore[arg-type]
            if brev != known_bright_rev:
                known_bright_rev = brev
                print("Helligkeit: Zeitplan aktualisiert", flush=True)

        # schedule + Wecker-Fades (1 Min hoch vor Alarm / 1 Min runter nach Aus)
        schedule_pct = float(brightness.current_pct())
        alarm_pct = None
        if settings_ui.ui.active():
            alarm_pct = 100.0
        elif chime.display_keep_day():
            alarm_pct = brightness.day_pct_value()
        else:
            post = brightness.post_alarm_pct()
            if post is not None:
                alarm_pct = post
            else:
                pre = brightness.pre_alarm_pct()
                if pre is not None:
                    alarm_pct = pre

        target_pct = schedule_pct if alarm_pct is None else float(alarm_pct)
        if not start_done:
            start_t = min(config.FADE_START_S, start_t + dt)
            u = _ease(start_t / max(0.05, config.FADE_START_S))
            bright_pct = target_pct * u
            if start_t >= config.FADE_START_S:
                start_done = True
                bright_pct = target_pct
        else:
            # Weich zum Ziel: große Sprünge in BRIGHT_RAMP_S, sonst kurzes Nachziehen
            gap = target_pct - bright_pct
            if abs(gap) < 0.05:
                bright_pct = target_pct
            else:
                if abs(gap) > 5.0:
                    fade_s = float(getattr(config, "BRIGHT_RAMP_S", 60.0))
                else:
                    fade_s = float(getattr(config, "FADE_BRIGHT_S", 1.4))
                fade_s = max(0.05, fade_s)
                bright_pct += gap * min(1.0, dt / fade_s)

        bi = int(round(bright_pct))
        # Boot: Panel nach Ziel (sonst bi=0 → HDMI-Aus-Blitz).
        # Danach: Panel nach sichtbarer Helligkeit — außer Hochdimmen aus Panel-Aus:
        # dann Panel früh an (min. 1%), Overlay hält das Bild noch dunkel.
        if not start_done:
            power_pct = int(round(target_pct))
        elif target_pct > 0 and brightness.panel_is_off():
            power_pct = max(bi, 1)
        else:
            power_pct = bi
        brightness.apply_power(power_pct)
        # log effective brightness (schedule or alarm override)
        log_i = int(round(bright_pct))
        if log_i != last_bright_log and (start_done or log_i <= 0 or alarm_pct is not None):
            last_bright_log = log_i
            tag = ""
            if chime.display_keep_day():
                tag = " (Wecker/Snooze)"
            elif brightness.post_alarm_dim_active():
                tag = " (Alarm-Aus Fade)"
            elif alarm_pct is not None:
                tag = " (Vor-Alarm Fade)"
            elif log_i <= 0:
                tag = " (schwarz)"
            print(f"Helligkeit: {log_i}%{tag}", flush=True)

        if xfade_old is not None or xfade_pend_old is not None:
            xfade_t = min(1.0, xfade_t + dt / max(0.05, config.FADE_VIDEO_S))
            if xfade_t >= 1.0:
                xfade_old = None
                xfade_pend_old = None

        video.update(dt)

        _paint_clock(
            screen, video, pend, theme_rgb, matte,
            xfade_old, xfade_pend_old, xfade_t,
        )

        # Setup-Banner nur wenn AP „von selbst“ aktiv — nicht bei manueller Uhr
        if (
            ap_mode
            and not suppress_ap_banner
            and not chime.alarm_ui_active()
            and not settings_ui.ui.active()
        ):
            screen.blit(ap_banner, (0, config.SCREEN_H - ap_banner.get_height()))

        if chime.alarm_ui_active():
            screen.blit(chime.alarm_overlay_surface(), (0, 0))
        elif settings_ui.ui.active():
            settings_ui.ui.draw(screen)

        # Handy-Live ohne Nacht-Dim / Panel-Schwarz (Hardware-Panel kann trotzdem aus)
        if preview.viewers_active():
            preview.publish(screen)

        alpha = brightness.overlay_alpha(bright_pct)
        if alpha > 0 and not settings_ui.ui.active() and not chime.alarm_ui_active():
            dim.fill((0, 0, 0, alpha))
            screen.blit(dim, (0, 0))

        pygame.display.flip()
        perf.tick()

    video.close()
    if web_owned and httpd is not None:
        httpd.shutdown()
    pygame.quit()
    return 0


def main() -> None:
    sys.exit(run())
