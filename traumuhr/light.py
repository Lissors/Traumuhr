"""One shared lamp: contact casts for hands; mild aniso project for pendulum."""
from __future__ import annotations

import math

from . import config


def light_pos() -> tuple[float, float]:
    """Single lamp, screen space (+X right, +Y down): upper-right."""
    return float(config.LIGHT_X), float(config.LIGHT_Y)


def light_from_at(x: float, y: float) -> tuple[float, float]:
    """Unit vector from (x,y) toward the lamp."""
    lx, ly = light_pos()
    dx, dy = lx - x, ly - y
    n = math.hypot(dx, dy) or 1.0
    return dx / n, dy / n


def light_from() -> tuple[float, float]:
    cx = config.DIAL_X + config.DIAL_SIZE * 0.5
    cy = config.DIAL_Y + config.DIAL_SIZE * 0.5
    return light_from_at(cx, cy)


def cast_offset(x: float, y: float, dist: float) -> tuple[float, float]:
    """Short contact shadow: away from lamp by `dist` px (hands/hub)."""
    lx, ly = light_from_at(x, y)
    return -lx * dist, -ly * dist


def project_aniso(x: float, y: float, kx: float, ky: float) -> tuple[float, float]:
    """Lamp projection with separate X/Y scale — X parallax, short Y cast."""
    lx, ly = light_pos()
    return lx + (x - lx) * kx, ly + (y - ly) * ky


def rod_edge_offsets(
    half_w: float, at_x: float, at_y: float
) -> tuple[tuple[float, float], tuple[float, float]]:
    lx, ly = light_from_at(at_x, at_y)
    return (lx * half_w * 0.35, ly * half_w * 0.35), (
        -lx * half_w * 0.40,
        -ly * half_w * 0.40,
    )
