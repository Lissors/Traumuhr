"""Black full-screen matte with circular openings for dial + pendulum."""
from __future__ import annotations

import numpy as np
import pygame
import pygame.surfarray as surfarray

from . import config


def build_passpartout(
    top_c: tuple[float, float] | None = None,
    bot_c: tuple[float, float] | None = None,
    top_d: float | None = None,
    bot_d: float | None = None,
) -> pygame.Surface:
    """Opaque black everywhere; AA-soft holes at configured circle centers.

    Optional args override config defaults when needed.
    """
    w, h = config.SCREEN_W, config.SCREEN_H
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 255))

    tc = top_c if top_c is not None else config.PASSEPARTOUT_TOP_C
    bc = bot_c if bot_c is not None else config.PASSEPARTOUT_BOT_C
    td = float(config.PASSEPARTOUT_TOP_D if top_d is None else top_d)
    bd = float(config.PASSEPARTOUT_BOT_D if bot_d is None else bot_d)

    alpha = surfarray.pixels_alpha(surf)
    # alpha is (W, H)
    xs = np.arange(w, dtype=np.float32)[:, None]
    ys = np.arange(h, dtype=np.float32)[None, :]

    holes = (
        (tc, td * 0.5),
        (bc, bd * 0.5),
    )
    for (cx, cy), r in holes:
        d = np.hypot(xs - cx, ys - cy)
        # coverage of the matte: 1 outside, 0 inside, soft 1px rim
        cov = np.clip(d - (r - 0.5), 0.0, 1.0)
        alpha[:] = (alpha.astype(np.float32) * cov).astype(np.uint8)

    del alpha
    return surf.convert_alpha()
