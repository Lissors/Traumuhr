"""On-device settings: 2× tippen → Wecker/Sounds; 3× tippen → Auswahlmenü."""
from __future__ import annotations

import time
from typing import Any

import pygame

from . import alarm_cfg
from . import chime
from . import config

DAY_NAMES = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
CMM_NAMES = ("Einfach", "Westminster")

_BLUE = (0, 120, 255)
_GRAY = (200, 200, 200)
_DARK = (40, 44, 52)
_WHITE = (255, 255, 255)
_GREEN = (40, 160, 80)
_MUTED = (120, 128, 140)


class SettingsUI:
    CLOSED = 0
    PAGE_ALARM = 1
    PAGE_AUDIO = 2

    # Fenster zum Zählen von Tipps (2 = Settings, 3 = Hub)
    MULTI_TAP_S = 0.55
    IDLE_S = 20.0
    # SDL/Wayland oft Finger+Maus für denselben Tip → sonst Doppel-Toggle
    TAP_DEBOUNCE_S = 0.12
    # Nach Öffnen Tip ignorieren (sonst trifft der 2. Tip den Button darunter)
    OPEN_GUARD_S = 0.45

    def __init__(self) -> None:
        self._page = self.CLOSED
        self._tap_count = 0
        self._tap_deadline = 0.0
        self._want_hub = False
        self._idle = 0.0
        self._draft: dict[str, Any] = {}
        self._edit_day = 0
        self._hits: list[tuple[pygame.Rect, str, Any]] = []
        self._font: pygame.font.Font | None = None
        self._font_lg: pygame.font.Font | None = None
        self._font_sm: pygame.font.Font | None = None
        self._dirty_surf = True
        self._cache: pygame.Surface | None = None
        self._ignore_until = 0.0
        self._last_tap_at = 0.0

    def active(self) -> bool:
        return self._page != self.CLOSED

    def want_hub(self) -> bool:
        """True nach 3-Fach-Touch → App beenden, Hub-Menü zeigen."""
        return self._want_hub

    def _ensure_fonts(self) -> None:
        if self._font is not None:
            return
        try:
            self._font = pygame.font.SysFont("dejavusans", 28, bold=True)
            self._font_lg = pygame.font.SysFont("dejavusans", 56, bold=True)
            self._font_sm = pygame.font.SysFont("dejavusans", 22, bold=True)
        except Exception:
            self._font = pygame.font.Font(None, 32)
            self._font_lg = pygame.font.Font(None, 64)
            self._font_sm = pygame.font.Font(None, 26)

    def open(self) -> None:
        cfg = alarm_cfg.load()
        self._draft = {
            "aa": int(cfg.get("aa", 0)),
            "ca": int(cfg.get("ca", 0)),
            "ad": int(cfg.get("ad", 0)),
            "times": list(cfg.get("times") or ["07:00"] * 7),
            "ak": int(cfg.get("ak", 0)),
            "av": int(cfg.get("av", 10)),
            "cv": int(cfg.get("cv", 10)),
            "cmm": int(cfg.get("cmm", 0)) % 2,
            "sv": int(cfg.get("sv", 0)),
        }
        while len(self._draft["times"]) < 7:
            self._draft["times"].append("07:00")
        # Keine Vorauswahl (sonst wirkt der heutige aktive Tag wieder „grün“)
        self._edit_day = -1
        self._page = self.PAGE_ALARM
        self._idle = 0.0
        self._dirty_surf = True
        now = time.monotonic()
        self._ignore_until = now + self.OPEN_GUARD_S
        self._last_tap_at = now
        # Hit-Rects sofort bauen (nicht erst nach dem nächsten Frame)
        self._ensure_fonts()
        self._cache = self._render()
        self._dirty_surf = False
        print("Settings: geöffnet", flush=True)

    def close(self, *, save: bool) -> None:
        if save and self._draft:
            alarm_cfg.save(
                {
                    "aa": self._draft["aa"],
                    "ca": self._draft["ca"],
                    "ad": self._draft["ad"],
                    "times": list(self._draft["times"]),
                    "ak": self._draft["ak"],
                    "av": self._draft["av"],
                    "cv": self._draft["cv"],
                    "cmm": self._draft["cmm"],
                    "sv": self._draft["sv"],
                }
            )
            print("Settings: gespeichert", flush=True)
        self._page = self.CLOSED
        self._draft = {}
        self._idle = 0.0
        self._dirty_surf = True
        self._cache = None
        self._hits = []
        self._tap_count = 0

    def tick(self, dt: float) -> None:
        now = time.monotonic()
        # Ausstehendes Multi-Tip auswerten (auch wenn Settings zu)
        if self._tap_count > 0 and now >= self._tap_deadline:
            n = self._tap_count
            self._tap_count = 0
            if n >= 3:
                self._want_hub = True
                print("Settings: 3-Fach-Touch → Hub", flush=True)
            elif n == 2 and not self.active() and not chime.alarm_ui_active():
                self.open()

        if not self.active():
            return
        self._idle += dt
        if self._idle >= self.IDLE_S:
            self.close(save=True)

    def handle_down(self, x: int, y: int) -> bool:
        """Return True if event consumed."""
        now = time.monotonic()
        if chime.alarm_ui_active():
            return False

        if self.active():
            if now < self._ignore_until:
                return True
            # Finger+Maus-Doppel-Events vom selben Tip verwerfen
            if (now - self._last_tap_at) < self.TAP_DEBOUNCE_S:
                return True
            self._last_tap_at = now
            self._idle = 0.0
            self._on_tap(x, y)
            return True

        return False

    def handle_up(self, _x: int, _y: int) -> None:
        if chime.alarm_ui_active() or self.active():
            return
        now = time.monotonic()
        if (now - self._last_tap_at) < self.TAP_DEBOUNCE_S:
            return
        self._last_tap_at = now
        if self._tap_count == 0 or now > self._tap_deadline:
            self._tap_count = 1
        else:
            self._tap_count += 1
        self._tap_deadline = now + self.MULTI_TAP_S

    def cancel_pending_tap(self) -> None:
        """Drop half-finished multi-tap (e.g. after a swipe)."""
        self._tap_count = 0

    def _on_tap(self, x: int, y: int) -> None:
        if not self._hits:
            self._ensure_fonts()
            self._cache = self._render()
            self._dirty_surf = False
        for rect, action, arg in self._hits:
            if rect.collidepoint(x, y):
                print(f"Settings: tip ({x},{y}) → {action} {arg!r}", flush=True)
                self._do(action, arg)
                self._dirty_surf = True
                return
        print(f"Settings: tip ({x},{y}) → kein Treffer", flush=True)

    def _do(self, action: str, arg: Any) -> None:
        d = self._draft
        if action == "save":
            self.close(save=True)
        elif action == "cancel":
            self.close(save=False)
        elif action == "audio":
            self._page = self.PAGE_AUDIO
        elif action == "back":
            self._page = self.PAGE_ALARM
        elif action == "toggle_aa":
            d["aa"] = 0 if int(d["aa"]) else 1
        elif action == "toggle_ca":
            d["ca"] = 0 if int(d["ca"]) else 1
        elif action == "day":
            # grau → grün (an+Auswahl) → blau (an) → grau (aus)
            i = int(arg)
            bit = 1 << i
            ad = int(d["ad"])
            active = bool((ad >> i) & 1)
            if not active:
                d["ad"] = ad | bit
                self._edit_day = i
            elif self._edit_day == i:
                # grün → blau (an lassen, Auswahl weg)
                self._edit_day = -1
            elif self._edit_day < 0:
                # blau ohne Auswahl → aus
                d["ad"] = ad & ~bit
            else:
                # anderer Tag ist grün: diesen blauen zur Auswahl machen
                self._edit_day = i
        elif action == "hour":
            self._bump_time(hours=int(arg))
        elif action == "min":
            self._bump_time(minutes=int(arg))
        elif action == "ak":
            tracks = alarm_cfg.list_alarm_tracks()
            n = len(tracks)
            cur = int(d["ak"])
            cur = (cur + int(arg)) % (n + 1)
            if cur < 0:
                cur += n + 1
            d["ak"] = cur
        elif action == "av":
            d["av"] = max(0, min(100, int(d["av"]) + int(arg)))
        elif action == "cv":
            d["cv"] = max(0, min(100, int(d["cv"]) + int(arg)))
        elif action == "cmm":
            d["cmm"] = 0 if int(d["cmm"]) else 1
        elif action == "test_alarm":
            # Preview only: once, no overlay (settings stay usable)
            chime.trigger_test_alarm(cfg=dict(d), overlay=False)
        elif action == "test_chime":
            chime.trigger_test_chime()
        elif action == "stop_sound":
            chime.stop_chime()

    def _bump_time(self, hours: int = 0, minutes: int = 0) -> None:
        i = self._edit_day
        if i < 0:
            ad = int(self._draft["ad"])
            for d in range(7):
                if (ad >> d) & 1:
                    i = d
                    break
            else:
                i = time.localtime().tm_wday
            self._edit_day = i
        t = str(self._draft["times"][i] or "07:00")
        try:
            hh, mm = t.split(":")
            h, m = int(hh), int(mm)
        except ValueError:
            h, m = 7, 0
        total = (h * 60 + m + hours * 60 + minutes) % (24 * 60)
        self._draft["times"][i] = f"{total // 60:02d}:{total % 60:02d}"

    def draw(self, screen: pygame.Surface) -> None:
        if not self.active():
            return
        self._ensure_fonts()
        if self._dirty_surf or self._cache is None:
            self._cache = self._render()
            self._dirty_surf = False
        screen.blit(self._cache, (0, 0))

    def _render(self) -> pygame.Surface:
        w, h = config.SCREEN_W, config.SCREEN_H
        surf = pygame.Surface((w, h))
        surf.fill(_DARK)
        self._hits = []
        if self._page == self.PAGE_ALARM:
            self._draw_alarm(surf)
        else:
            self._draw_audio(surf)
        return surf

    def _btn(
        self,
        surf: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        action: str,
        arg: Any = None,
        *,
        bg: tuple[int, int, int] = _BLUE,
        fg: tuple[int, int, int] = _WHITE,
        font: pygame.font.Font | None = None,
    ) -> None:
        pygame.draw.rect(surf, bg, rect, border_radius=14)
        f = font or self._font
        assert f is not None
        text = f.render(label, True, fg)
        surf.blit(
            text,
            (
                rect.x + (rect.w - text.get_width()) // 2,
                rect.y + (rect.h - text.get_height()) // 2,
            ),
        )
        # copy rect — never share mutable instances across hits
        self._hits.append((rect.copy(), action, arg))

    def _label(
        self,
        surf: pygame.Surface,
        text: str,
        y: int,
        *,
        font: pygame.font.Font | None = None,
        color: tuple[int, int, int] = _WHITE,
    ) -> None:
        f = font or self._font
        assert f is not None
        t = f.render(text, True, color)
        surf.blit(t, ((config.SCREEN_W - t.get_width()) // 2, y))

    def _draw_alarm(self, surf: pygame.Surface) -> None:
        assert self._font and self._font_lg and self._font_sm
        d = self._draft
        w = config.SCREEN_W
        pad = 20
        y = 28
        self._label(surf, "Wecker", y, font=self._font_lg)
        y += 78

        on = int(d["aa"]) == 1
        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 72),
            "Wecker AN" if on else "Wecker AUS",
            "toggle_aa",
            bg=_GREEN if on else _MUTED,
        )
        y += 88

        edit = self._edit_day if self._edit_day >= 0 else time.localtime().tm_wday
        tstr = str(d["times"][edit])
        day_hint = DAY_NAMES[edit] if self._edit_day >= 0 else DAY_NAMES[edit]
        self._label(
            surf,
            f"Zeit ({day_hint})",
            y,
            font=self._font_sm,
            color=_GRAY,
        )
        y += 32
        bw = (w - 2 * pad - 16) // 2
        self._btn(surf, pygame.Rect(pad, y, bw, 72), "Stunde -", "hour", -1)
        self._btn(surf, pygame.Rect(pad + bw + 16, y, bw, 72), "Stunde +", "hour", 1)
        y += 86
        self._label(surf, tstr, y, font=self._font_lg)
        y += 72
        self._btn(surf, pygame.Rect(pad, y, bw, 72), "Min -5", "min", -5)
        self._btn(surf, pygame.Rect(pad + bw + 16, y, bw, 72), "Min +5", "min", 5)
        y += 92

        gap = 8
        dw = (w - 2 * pad - 6 * gap) // 7
        for i, name in enumerate(DAY_NAMES):
            active = (int(d["ad"]) >> i) & 1
            editing = i == self._edit_day
            bg = _GREEN if editing and active else (_BLUE if active else (70, 74, 82))
            r = pygame.Rect(pad + i * (dw + gap), y, dw, 60)
            self._btn(surf, r, name, "day", i, bg=bg, font=self._font_sm)
        y += 80

        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 68),
            "Sounds >",
            "audio",
            bg=(70, 90, 130),
        )
        y += 84
        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 76),
            "Speichern",
            "save",
            bg=_GREEN,
        )
        y += 90
        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 60),
            "Abbrechen",
            "cancel",
            bg=(70, 74, 82),
            font=self._font_sm,
        )

    def _draw_audio(self, surf: pygame.Surface) -> None:
        assert self._font and self._font_lg and self._font_sm
        d = self._draft
        w = config.SCREEN_W
        pad = 20
        y = 24
        self._label(surf, "Sounds", y, font=self._font_lg)
        y += 70

        tracks = alarm_cfg.list_alarm_tracks()
        ak = int(d["ak"])
        if ak <= 0:
            tname = "Zufall"
        elif 1 <= ak <= len(tracks):
            tname = tracks[ak - 1]
            if len(tname) > 28:
                tname = tname[:25] + "..."
        else:
            tname = f"#{ak}"
        self._label(surf, "Weckton", y, font=self._font_sm, color=_GRAY)
        y += 28
        bw = 72
        self._btn(surf, pygame.Rect(pad, y, bw, 68), "<", "ak", -1)
        mid = pygame.Rect(pad + bw + 10, y, w - 2 * pad - 2 * bw - 20, 68)
        pygame.draw.rect(surf, (55, 60, 70), mid, border_radius=14)
        tt = self._font_sm.render(tname, True, _WHITE)
        surf.blit(
            tt,
            (
                mid.x + (mid.w - tt.get_width()) // 2,
                mid.y + (mid.h - tt.get_height()) // 2,
            ),
        )
        self._btn(surf, pygame.Rect(w - pad - bw, y, bw, 68), ">", "ak", 1)
        y += 82

        self._label(
            surf,
            f"Wecker-Lautstaerke  {int(d['av'])}%",
            y,
            font=self._font_sm,
            color=_GRAY,
        )
        y += 28
        half = (w - 2 * pad - 16) // 2
        self._btn(surf, pygame.Rect(pad, y, half, 64), "-5", "av", -5)
        self._btn(surf, pygame.Rect(pad + half + 16, y, half, 64), "+5", "av", 5)
        y += 76

        ca_on = int(d["ca"]) == 1
        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 64),
            "Stundenton AN" if ca_on else "Stundenton AUS",
            "toggle_ca",
            bg=_GREEN if ca_on else _MUTED,
        )
        y += 76

        cmm = int(d["cmm"]) % 2
        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 64),
            f"Modus: {CMM_NAMES[cmm]}",
            "cmm",
            bg=(70, 90, 130),
        )
        y += 76

        self._label(
            surf,
            f"Stunden-Lautstaerke  {int(d['cv'])}%",
            y,
            font=self._font_sm,
            color=_GRAY,
        )
        y += 28
        self._btn(surf, pygame.Rect(pad, y, half, 64), "-5", "cv", -5)
        self._btn(surf, pygame.Rect(pad + half + 16, y, half, 64), "+5", "cv", 5)
        y += 76

        self._btn(
            surf,
            pygame.Rect(pad, y, half, 60),
            "Wecker-Test",
            "test_alarm",
            bg=(40, 70, 90),
            font=self._font_sm,
        )
        self._btn(
            surf,
            pygame.Rect(pad + half + 16, y, half, 60),
            "Stunden-Test",
            "test_chime",
            bg=(40, 70, 90),
            font=self._font_sm,
        )
        y += 70
        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 54),
            "Stop",
            "stop_sound",
            bg=(70, 74, 82),
            font=self._font_sm,
        )
        y += 68

        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 64),
            "< Zurueck",
            "back",
            bg=(70, 90, 130),
        )
        y += 76
        self._btn(
            surf,
            pygame.Rect(pad, y, w - 2 * pad, 68),
            "Speichern",
            "save",
            bg=_GREEN,
        )


ui = SettingsUI()
