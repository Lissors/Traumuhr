"""AA hour/minute hands — short contact shadows from shared lamp (under the hands)."""
from __future__ import annotations

import math
from datetime import datetime

import pygame
import pygame.surfarray as surfarray

from . import config
from . import gfx
from . import light


def _hand_ends(
    cx: float, cy: float, angle_deg: float, length: float, back: float
) -> tuple[float, float, float, float]:
    rad = math.radians(angle_deg)
    s, c = math.sin(rad), math.cos(rad)
    x0 = cx - s * back
    y0 = cy + c * back
    x1 = cx + s * length
    y1 = cy - c * length
    return x0, y0, x1, y1


def draw_numerals(
    surf: pygame.Surface,
    color: tuple[int, int, int] | None = None,
    center: tuple[float, float] | None = None,
) -> None:
    color = color or config.HAND_COLOR
    if center is None:
        cx = config.DIAL_X + config.DIAL_SIZE * 0.5
        cy = config.DIAL_Y + config.DIAL_SIZE * 0.5
    else:
        cx, cy = float(center[0]), float(center[1])
    r_outer = config.DIAL_SIZE * 0.475
    len_n = config.DIAL_SIZE * 0.045
    w_n = max(2.5, 3.5 * config.S)
    len_q = config.DIAL_SIZE * 0.085
    w_q = max(4.0, 6.0 * config.S)

    rgb = surfarray.pixels3d(surf)
    try:
        for hour in range(12):
            ang = math.radians(hour * 30.0)
            s, c = math.sin(ang), math.cos(ang)
            quarter = hour % 3 == 0
            length = len_q if quarter else len_n
            width = w_q if quarter else w_n
            x0 = cx + s * (r_outer - length)
            y0 = cy - c * (r_outer - length)
            x1 = cx + s * r_outer
            y1 = cy - c * r_outer
            gfx.thick_line_aa(rgb, x0, y0, x1, y1, color, width, 1.0)
    finally:
        del rgb


def draw_hands(
    surf: pygame.Surface,
    now: datetime | None = None,
    hand_color: tuple[int, int, int] | None = None,
    center: tuple[float, float] | None = None,
) -> None:
    now = now or datetime.now()
    hand_color = hand_color or config.HAND_COLOR
    h = now.hour % 12
    m = now.minute
    sec = now.second
    minute_angle = m * 6.0 + sec * 0.1
    hour_angle = h * 30.0 + m * 0.5 + sec * (0.5 / 60.0)

    if center is None:
        cx = config.DIAL_X + config.DIAL_SIZE * 0.5
        cy = config.DIAL_Y + config.DIAL_SIZE * 0.5
    else:
        cx, cy = float(center[0]), float(center[1])
    # one offset from shared lamp at hub — short, sits under the hands
    shx, shy = light.cast_offset(cx, cy, config.HAND_SHADOW_DIST)
    hx, hy = light.cast_offset(cx, cy, config.HUB_SHADOW_DIST)

    rgb = surfarray.pixels3d(surf)
    try:
        for angle, length, back, width in (
            (
                hour_angle,
                config.HAND_HOUR_LEN,
                config.HAND_HOUR_BACK,
                config.HAND_HOUR_W,
            ),
            (
                minute_angle,
                config.HAND_MIN_LEN,
                config.HAND_MIN_BACK,
                config.HAND_MIN_W,
            ),
        ):
            x0, y0, x1, y1 = _hand_ends(cx, cy, angle, length, back)
            # shadow first (thin), then solid hand on top — never a blob on the tip
            gfx.thick_line_aa(
                rgb,
                x0 + shx,
                y0 + shy,
                x1 + shx,
                y1 + shy,
                config.SHADOW_COLOR,
                width + 1.5 * config.S,
                config.HAND_SHADOW_A,
            )
            gfx.thick_line_aa(rgb, x0, y0, x1, y1, hand_color, width, 1.0)

        gfx.soft_disc(
            rgb, cx + hx, cy + hy, 11.0 * config.S, config.SHADOW_COLOR, 0.20
        )
        gfx.fill_disc_aa(rgb, cx, cy, config.HAND_HUB_R, hand_color, 1.0)
    finally:
        del rgb
