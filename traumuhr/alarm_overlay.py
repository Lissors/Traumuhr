"""Blind-friendly alarm overlay (ESP drawAlarmOverlay port, portrait)."""
from __future__ import annotations

import pygame

from . import config

_cached: pygame.Surface | None = None


def build_surface() -> pygame.Surface:
    """Full-screen: top = Schlummer, bottom = Alarm aus."""
    global _cached
    if _cached is not None:
        return _cached
    w, h = config.SCREEN_W, config.SCREEN_H
    surf = pygame.Surface((w, h))
    surf.fill((255, 255, 255))
    mid = h // 2
    # Snooze (gray)
    pygame.draw.rect(surf, (200, 200, 200), pygame.Rect(24, 24, w - 48, mid - 48))
    # Stop (blue)
    pygame.draw.rect(surf, (0, 120, 255), pygame.Rect(24, mid + 24, w - 48, h - mid - 48))
    try:
        font = pygame.font.SysFont("dejavusans", 48, bold=True)
    except Exception:
        font = pygame.font.Font(None, 56)

    def _center(text: str, color: tuple[int, int, int], cy: int) -> None:
        t = font.render(text, True, color)
        # shrink if too wide
        max_w = w - 80
        if t.get_width() > max_w:
            scale = max_w / t.get_width()
            t = pygame.transform.smoothscale(
                t, (max(1, int(t.get_width() * scale)), max(1, int(t.get_height() * scale)))
            )
        surf.blit(t, ((w - t.get_width()) // 2, cy - t.get_height() // 2))

    _center("SCHLUMMERN (5 Min)", (0, 0, 0), mid // 2)
    _center("ALARM AUS", (255, 255, 255), mid + (h - mid) // 2)
    _cached = surf
    return surf


def hit_is_snooze(y: int) -> bool:
    """True = upper half (snooze), False = lower half (stop)."""
    return int(y) < config.SCREEN_H // 2
