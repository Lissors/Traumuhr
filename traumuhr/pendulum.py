"""Pendulum: live bob lighting + dynamic cast shadow from shared lamp."""
from __future__ import annotations

import math
import time

import pygame
import pygame.surfarray as surfarray

from . import config
from . import gfx
from . import light


class Pendulum:
    def __init__(self) -> None:
        self._t0 = time.perf_counter()
        self._bob_color = config.PEND_BOB_COLOR
        self._rod_color = config.PEND_ROD_COLOR
        self._bg_color = config.PEND_BG
        self._bob_lf: tuple[float, float] | None = None
        self._bob = gfx.make_bob_surface(config.PEND_BOB_DIAM, self._bob_color)
        self._bob_c = self._bob.get_width() * 0.5
        px, py = config.PEND_PIVOT
        rx, ry = config.PEND_REST
        self._pivot = (float(px), float(py))
        self._length = math.hypot(rx - px, ry - py)
        self._top_c = (float(px), float(py))
        self._bot_c = (float(rx), float(ry))
        self._top_d = float(config.PASSEPARTOUT_TOP_D)
        self._bot_d = float(config.PASSEPARTOUT_BOT_D)
        max_x = self._bot_d * 0.5 - config.PEND_BOB_R - 6.0
        if self._length > 1.0 and max_x > 0:
            self._amp = min(
                config.PEND_AMP_RAD, math.asin(min(1.0, max_x / self._length))
            )
        else:
            self._amp = config.PEND_AMP_RAD

    def set_centers(
        self,
        top_c: tuple[float, float],
        bot_c: tuple[float, float],
        top_d: float | None = None,
        bot_d: float | None = None,
    ) -> None:
        """Update pivot/rest / opening diameters; keeps swing length."""
        self._pivot = (float(top_c[0]), float(top_c[1]))
        rx, ry = float(bot_c[0]), float(bot_c[1])
        self._length = math.hypot(rx - self._pivot[0], ry - self._pivot[1])
        self._top_c = (float(top_c[0]), float(top_c[1]))
        self._bot_c = (rx, ry)
        self._top_d = float(
            config.PASSEPARTOUT_TOP_D if top_d is None else top_d
        )
        self._bot_d = float(
            config.PASSEPARTOUT_BOT_D if bot_d is None else bot_d
        )
        max_x = self._bot_d * 0.5 - config.PEND_BOB_R - 6.0
        if self._length > 1.0 and max_x > 0:
            self._amp = min(
                config.PEND_AMP_RAD, math.asin(min(1.0, max_x / self._length))
            )
        else:
            self._amp = config.PEND_AMP_RAD

    def apply_theme(
        self,
        bob: tuple[int, int, int] | None = None,
        rod: tuple[int, int, int] | None = None,
        pend_bg: tuple[int, int, int] | None = None,
    ) -> None:
        if bob is not None and bob != self._bob_color:
            self._bob_color = bob
            self._bob_lf = None
            self._bob = gfx.make_bob_surface(config.PEND_BOB_DIAM, self._bob_color)
            self._bob_c = self._bob.get_width() * 0.5
        if rod is not None:
            self._rod_color = rod
        if pend_bg is not None:
            self._bg_color = pend_bg

    def phase(self) -> float:
        """0..1 over one full swing period (sin: +1 right @0.25, −1 left @0.75)."""
        t = time.perf_counter() - self._t0
        return (t / config.PEND_PERIOD_S) % 1.0

    def angle(self) -> float:
        return self._amp * math.sin(2.0 * math.pi * self.phase())

    def _ensure_bob(self, bx: float, by: float) -> None:
        """Rebuild bob when light direction at bob moves (spot crawls on sphere)."""
        lf = light.light_from_at(bx, by)
        prev = self._bob_lf
        if prev is not None and (lf[0] - prev[0]) ** 2 + (lf[1] - prev[1]) ** 2 < 1e-4:
            return
        self._bob_lf = lf
        self._bob = gfx.make_bob_surface(
            config.PEND_BOB_DIAM, self._bob_color, light_from=lf
        )
        self._bob_c = self._bob.get_width() * 0.5

    def draw(self, surf: pygame.Surface) -> None:
        top_cy = self._top_c[1]
        top_r = self._top_d * 0.5
        field_top = int(math.floor(top_cy + top_r)) + 1
        field_h = config.PEND_Y + config.PEND_H - field_top
        if field_h > 0:
            surf.fill(
                self._bg_color,
                (config.PEND_X, field_top, config.PEND_W, field_h),
            )

        px, py = self._pivot
        ang = self.angle()
        bx = px + math.sin(ang) * self._length
        by = py + math.cos(ang) * self._length
        self._ensure_bob(bx, by)

        clip_y = float(field_top) + config.PEND_ROD_W * 0.5 + 1.5
        if by > py + 1e-6:
            t = (clip_y - py) / (by - py)
            t = max(0.0, min(1.0, t))
            rx0 = px + t * (bx - px)
            ry0 = py + t * (by - py)
        else:
            rx0, ry0 = bx, by

        sh_bob = light.project_aniso(
            bx, by, config.BOB_SHADOW_KX, config.BOB_SHADOW_KY
        )
        # KY>1 pushes projected points down — start higher on the rod so the
        # cast still begins at the passpartout opening (full visible length).
        lx, ly = light.light_pos()
        ky = float(config.ROD_SHADOW_KY)
        if ky > 1e-6 and by > py + 1e-6:
            ry_src = ly + (clip_y - ly) / ky
            t_src = (ry_src - py) / (by - py)
            t_src = max(0.0, min(1.0, t_src))
            rx_src = px + t_src * (bx - px)
        else:
            rx_src, ry_src = rx0, ry0
        sh_r0 = light.project_aniso(
            rx_src, ry_src, config.ROD_SHADOW_KX, config.ROD_SHADOW_KY
        )
        # End at bob-shadow center so the rod cast meets the disc
        sh_r1 = sh_bob

        ocx, ocy = self._bot_c
        orad = self._bot_d * 0.5 - 1.5
        clip = dict(clip_cx=ocx, clip_cy=ocy, clip_r=orad)

        rgb = surfarray.pixels3d(surf)
        try:
            if by > clip_y:
                gfx.thick_line_aa(
                    rgb,
                    sh_r0[0],
                    sh_r0[1],
                    sh_r1[0],
                    sh_r1[1],
                    config.SHADOW_COLOR,
                    (config.PEND_ROD_W + 1.0 * config.S) * 0.35,
                    config.PEND_SHADOW_A * 0.45,
                )
            gfx.soft_disc(
                rgb,
                sh_bob[0],
                sh_bob[1],
                config.PEND_SHADOW_R,
                config.SHADOW_COLOR,
                config.PEND_SHADOW_A,
                stretch_x=1.08,
                stretch_y=0.95,
                **clip,
            )

            if by > clip_y:
                mid_x, mid_y = 0.5 * (rx0 + bx), 0.5 * (ry0 + by)
                hi_off, sh_off = light.rod_edge_offsets(
                    config.PEND_ROD_W * 0.5, mid_x, mid_y
                )
                shade = tuple(max(0, int(c * 0.72)) for c in self._rod_color)
                hi = tuple(min(255, int(c * 1.45 + 28)) for c in self._rod_color)
                gfx.thick_line_aa(
                    rgb,
                    rx0 + sh_off[0],
                    ry0 + sh_off[1],
                    bx + sh_off[0],
                    by + sh_off[1],
                    shade,
                    config.PEND_ROD_W * 0.92,
                    0.55,
                )
                gfx.thick_line_aa(
                    rgb,
                    rx0,
                    ry0,
                    bx,
                    by,
                    self._rod_color,
                    config.PEND_ROD_W,
                    1.0,
                )
                gfx.thick_line_aa(
                    rgb,
                    rx0 + hi_off[0],
                    ry0 + hi_off[1],
                    bx + hi_off[0],
                    by + hi_off[1],
                    hi,
                    config.PEND_ROD_W * 0.38,
                    0.55,
                )
        finally:
            del rgb

        surf.blit(
            self._bob,
            (int(round(bx - self._bob_c)), int(round(by - self._bob_c))),
        )
