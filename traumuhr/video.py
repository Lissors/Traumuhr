"""Looping dial video — stream decode (Pi 2 GB friendly)."""
from __future__ import annotations

from pathlib import Path

import pygame

from . import config


class DialVideo:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else Path("")
        self._cap = None
        self._frame: pygame.Surface | None = None
        self._accum = 0.0
        self._frame_dt = 1.0 / 15.0
        self.ok = False
        self._cv2 = None
        self._out_size = int(config.VIDEO_SIZE)
        if path is not None and self.path.is_file():
            self._open(self.path)

    def set_out_size(self, size: int) -> None:
        """Output frame edge length in px."""
        size = max(1, int(size))
        if size == self._out_size:
            return
        self._out_size = size
        if self._frame is not None:
            self._frame = pygame.transform.smoothscale(self._frame, (size, size))
        elif self.path == Path("__pur__"):
            self._frame = pygame.Surface((size, size))
            self._frame.fill(config.FACE_FALLBACK)

    def _open(self, path: Path) -> None:
        try:
            import cv2  # type: ignore
        except Exception:
            return
        self._cv2 = cv2
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 15.0)
        if fps > 1e-3:
            self._frame_dt = 1.0 / fps
        self._cap = cap
        self.ok = self._read_one()

    def _read_one(self) -> bool:
        if self._cap is None or self._cv2 is None:
            return False
        ok, bgr = self._cap.read()
        if not ok:
            self._cap.set(self._cv2.CAP_PROP_POS_FRAMES, 0)
            ok, bgr = self._cap.read()
            if not ok:
                return False
        size = (self._out_size, self._out_size)
        if bgr.shape[1] != size[0] or bgr.shape[0] != size[1]:
            bgr = self._cv2.resize(bgr, size, interpolation=self._cv2.INTER_AREA)
        rgb = self._cv2.cvtColor(bgr, self._cv2.COLOR_BGR2RGB)
        self._frame = pygame.image.frombuffer(rgb.tobytes(), size, "RGB").convert()
        return True

    def update(self, dt: float) -> None:
        if not self.ok:
            return
        self._accum += dt
        while self._accum >= self._frame_dt:
            self._accum -= self._frame_dt
            if not self._read_one():
                self.ok = False
                return

    def blit(self, dest: pygame.Surface, xy: tuple[int, int]) -> None:
        if self._frame is not None:
            dest.blit(self._frame, xy)
        else:
            s = self._out_size
            dest.fill(config.FACE_FALLBACK, (*xy, s, s))

    def snapshot(self) -> pygame.Surface | None:
        """Copy of the current dial frame (for crossfades)."""
        if self._frame is None:
            return None
        return self._frame.copy()

    def set_blank(self, color: tuple[int, int, int] = (0, 0, 0)) -> None:
        """No dial video — solid dial background (Pur mode)."""
        old = self._cap
        self._cap = None
        self.ok = False
        self._accum = 0.0
        self.path = Path("__pur__")
        self._frame = pygame.Surface((self._out_size, self._out_size))
        self._frame.fill(color)
        if old is not None:
            old.release()

    def reload(self, path: Path) -> bool:
        """Switch to another MP4; keeps last frame if open fails."""
        path = Path(path)
        if not path.is_file():
            return False
        old = self._cap
        self._cap = None
        self.ok = False
        self._accum = 0.0
        self.path = path
        self._open(path)
        if old is not None:
            old.release()
        return self.ok

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
