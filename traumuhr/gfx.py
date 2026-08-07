"""Antialiased drawing helpers (ported from ESP ui_clock AA path)."""
from __future__ import annotations

import math

import numpy as np
import pygame


def _clamp01(a: np.ndarray) -> np.ndarray:
    return np.clip(a, 0.0, 1.0)


def blend(rgb: np.ndarray, color: tuple[int, int, int], cov: np.ndarray) -> None:
    """In-place blend. rgb: (W,H,3) uint8 view; cov: (W,H) float 0..1."""
    if cov.size == 0:
        return
    a = cov.astype(np.float32)[..., None]
    src = rgb.astype(np.float32)
    c = np.array(color, dtype=np.float32).reshape(1, 1, 3)
    out = src * (1.0 - a) + c * a
    rgb[:] = np.clip(out, 0, 255).astype(np.uint8)


def thick_line_aa(
    rgb: np.ndarray,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    color: tuple[int, int, int],
    thick: float,
    alpha: float = 1.0,
) -> None:
    """Capsule AA line (ESP draw_thick_line_aa). rgb is (W,H,3)."""
    w, h = rgb.shape[0], rgb.shape[1]
    half = thick * 0.5
    dx, dy = bx - ax, by - ay
    len2 = dx * dx + dy * dy
    x0 = max(0, int(math.floor(min(ax, bx) - half - 1)))
    y0 = max(0, int(math.floor(min(ay, by) - half - 1)))
    x1 = min(w - 1, int(math.ceil(max(ax, bx) + half + 1)))
    y1 = min(h - 1, int(math.ceil(max(ay, by) + half + 1)))
    if x1 < x0 or y1 < y0:
        return

    xs = np.arange(x0, x1 + 1, dtype=np.float32)[:, None]
    ys = np.arange(y0, y1 + 1, dtype=np.float32)[None, :]
    if len2 > 1e-6:
        t = ((xs - ax) * dx + (ys - ay) * dy) / len2
        t = np.clip(t, 0.0, 1.0)
    else:
        t = np.zeros_like(xs + ys)
    px = ax + t * dx
    py = ay + t * dy
    d2 = (xs - px) ** 2 + (ys - py) ** 2
    inner = half - 0.5
    outer = half + 0.5
    outer2 = outer * outer
    d = np.sqrt(np.maximum(d2, 0.0))
    cov = np.where(d2 <= (inner * inner if inner > 0 else -1.0), 1.0, outer - d)
    cov = _clamp01(cov) * alpha
    cov = np.where(d2 > outer2, 0.0, cov)
    # cov is (W_slice, H_slice) with xs as first axis — matches rgb[x,y]
    blend(rgb[x0 : x1 + 1, y0 : y1 + 1], color, cov)


def fill_disc_aa(
    rgb: np.ndarray,
    cx: float,
    cy: float,
    r: float,
    color: tuple[int, int, int],
    alpha: float = 1.0,
) -> None:
    w, h = rgb.shape[0], rgb.shape[1]
    x0 = max(0, int(math.floor(cx - r - 1)))
    y0 = max(0, int(math.floor(cy - r - 1)))
    x1 = min(w - 1, int(math.ceil(cx + r + 1)))
    y1 = min(h - 1, int(math.ceil(cy + r + 1)))
    if x1 < x0 or y1 < y0:
        return
    xs = np.arange(x0, x1 + 1, dtype=np.float32)[:, None]
    ys = np.arange(y0, y1 + 1, dtype=np.float32)[None, :]
    cov = _clamp01(r + 0.5 - np.hypot(xs - cx, ys - cy)) * alpha
    blend(rgb[x0 : x1 + 1, y0 : y1 + 1], color, cov)


def soft_disc(
    rgb: np.ndarray,
    cx: float,
    cy: float,
    r: float,
    color: tuple[int, int, int],
    max_a: float,
    *,
    stretch_x: float = 1.0,
    stretch_y: float = 1.0,
    clip_cx: float | None = None,
    clip_cy: float | None = None,
    clip_r: float | None = None,
) -> None:
    """Soft feathered disc / ellipse shadow (optional circular clip)."""
    w, h = rgb.shape[0], rgb.shape[1]
    sx = max(0.35, float(stretch_x))
    sy = max(0.35, float(stretch_y))
    rx, ry = r * sx, r * sy
    x0 = max(0, int(math.floor(cx - rx - 1)))
    y0 = max(0, int(math.floor(cy - ry - 1)))
    x1 = min(w - 1, int(math.ceil(cx + rx + 1)))
    y1 = min(h - 1, int(math.ceil(cy + ry + 1)))
    if x1 < x0 or y1 < y0:
        return
    xs = np.arange(x0, x1 + 1, dtype=np.float32)[:, None]
    ys = np.arange(y0, y1 + 1, dtype=np.float32)[None, :]
    d = np.hypot((xs - cx) / sx, (ys - cy) / sy)
    feather = r * 0.62
    a = np.full_like(d, max_a)
    edge = d > (r - feather)
    a = np.where(edge, max_a * (r - d) / max(feather, 1e-6), a)
    a = np.where(d > r, 0.0, a)
    a = np.maximum(a, 0.0)
    if clip_cx is not None and clip_cy is not None and clip_r is not None:
        inside = np.hypot(xs - clip_cx, ys - clip_cy) <= float(clip_r)
        a = np.where(inside, a, 0.0)
    blend(rgb[x0 : x1 + 1, y0 : y1 + 1], color, a)


def soft_capsule(
    rgb: np.ndarray,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    color: tuple[int, int, int],
    thick: float,
    max_a: float,
    *,
    clip_cx: float | None = None,
    clip_cy: float | None = None,
    clip_r: float | None = None,
) -> None:
    """Soft feathered capsule (rod / hand penumbra), optional circular clip."""
    w, h = rgb.shape[0], rgb.shape[1]
    half = thick * 0.5
    feather = max(2.0, thick * 0.55)
    dx, dy = bx - ax, by - ay
    len2 = dx * dx + dy * dy
    pad = half + feather + 1.0
    x0 = max(0, int(math.floor(min(ax, bx) - pad)))
    y0 = max(0, int(math.floor(min(ay, by) - pad)))
    x1 = min(w - 1, int(math.ceil(max(ax, bx) + pad)))
    y1 = min(h - 1, int(math.ceil(max(ay, by) + pad)))
    if x1 < x0 or y1 < y0:
        return
    xs = np.arange(x0, x1 + 1, dtype=np.float32)[:, None]
    ys = np.arange(y0, y1 + 1, dtype=np.float32)[None, :]
    if len2 > 1e-6:
        t = ((xs - ax) * dx + (ys - ay) * dy) / len2
        t = np.clip(t, 0.0, 1.0)
    else:
        t = np.zeros_like(xs + ys)
    px = ax + t * dx
    py = ay + t * dy
    d = np.sqrt(np.maximum((xs - px) ** 2 + (ys - py) ** 2, 0.0))
    core = half * 0.55
    a = np.where(
        d <= core,
        max_a,
        max_a * (1.0 - (d - core) / max(half + feather - core, 1e-6)),
    )
    a = np.clip(a, 0.0, max_a)
    a = np.where(d > half + feather, 0.0, a)
    if clip_cx is not None and clip_cy is not None and clip_r is not None:
        inside = np.hypot(xs - clip_cx, ys - clip_cy) <= float(clip_r)
        a = np.where(inside, a, 0.0)
    blend(rgb[x0 : x1 + 1, y0 : y1 + 1], color, a)


def make_bob_surface(
    diam: int,
    bob_color: tuple[int, int, int],
    hilite: tuple[int, int, int] = (255, 255, 255),
    light_from: tuple[float, float] | None = None,
) -> pygame.Surface:
    """Generated bob with AA rim + directional lighting (shared key light)."""
    from . import light as lightmod

    spr = diam + 4
    c = spr * 0.5
    R = diam * 0.5 - 1.0
    if light_from is None:
        lx, ly = lightmod.light_from()
    else:
        n = math.hypot(light_from[0], light_from[1]) or 1.0
        lx, ly = light_from[0] / n, light_from[1] / n
    # highlight sits toward the light on the sphere (moves when light_from changes)
    hlx, hly = c + lx * R * 0.45, c + ly * R * 0.45
    hlr = R * 0.52
    surf = pygame.Surface((spr, spr), pygame.SRCALPHA)
    px = pygame.surfarray.pixels3d(surf)
    pa = pygame.surfarray.pixels_alpha(surf)
    xs = np.arange(spr, dtype=np.float32)[:, None]
    ys = np.arange(spr, dtype=np.float32)[None, :]
    db = np.hypot(xs - c, ys - c)
    cov = _clamp01(R + 0.5 - db)
    # sphere normal in screen plane
    nx = (xs - c) / max(R, 1e-6)
    ny = (ys - c) / max(R, 1e-6)
    ndotl = np.clip(nx * lx + ny * ly, 0.0, 1.0)
    # wrap a bit so the dark side stays readable
    shade = 0.38 + 0.62 * ndotl
    rim = R - 5.0 * (diam / 128.0)
    base = np.zeros((spr, spr, 3), dtype=np.float32)
    bc = np.array(bob_color, dtype=np.float32)
    rim_col = bc * 0.55
    for i in range(3):
        body = bc[i] * shade
        base[:, :, i] = np.where(db >= rim, rim_col[i] * shade, body)
    # specular / soft hilite toward light (kept subtle — spot was too hot)
    dh = np.hypot(xs - hlx, ys - hly)
    hl = _clamp01(1.0 - dh / max(hlr, 1e-6)) ** 1.45 * 0.42
    hl = np.where((dh < hlr) & (db < rim), hl, 0.0)[..., None]
    hc = np.array(hilite, dtype=np.float32).reshape(1, 1, 3)
    base = base * (1.0 - hl) + hc * hl
    # soft contact darkening opposite light (AO-ish)
    ao = _clamp01((-nx * lx - ny * ly) * 0.22)
    ao = np.where(db < rim, ao, 0.0)[..., None]
    base = base * (1.0 - ao)
    px[:] = np.clip(base, 0, 255).astype(np.uint8)
    pa[:] = np.clip(cov * 255.0, 0, 255).astype(np.uint8)
    del px, pa
    return surf.convert_alpha()
