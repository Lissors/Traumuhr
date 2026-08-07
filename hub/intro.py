"""Künstlerisches Traumuhr-Intro (Standalone, Portrait 600×1024).

PC-Test:
  python hub/intro.py
  python hub/intro.py --fullscreen
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import tkinter as tk

SCREEN_W = 600
SCREEN_H = 1024

# helles Papier (invertiert zum dunklen Galerie-Look)
BG_RGB = (248, 246, 242)
BG_HEX = "#f8f6f2"

HUB_DIR = Path(__file__).resolve().parent
PORTRAIT_CANDIDATES = (
    HUB_DIR / "assets" / "portrait.png",
    HUB_DIR.parent / "traumuhr" / "webpages" / "portrait.png",
)

# Timing (Sekunden) — sanftes, längeres Einblenden
FADE_IN_S = 5.0
HOLD_S = 3.6
FADE_OUT_S = 2.2
BRAND_DELAY_S = 1.8  # Marke etwas nach dem Portrait


def _ease(t: float) -> float:
    """Smootherstep — weicher Anlauf als klassisches Smoothstep."""
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _find_portrait() -> Path | None:
    for p in PORTRAIT_CANDIDATES:
        if p.is_file():
            return p
    return None


def _load_portrait_rgba(size: int = 420):
    from PIL import Image

    path = _find_portrait()
    if path is None:
        return None
    # Asset ist bereits dunkle Linien auf Transparent (Hub-Portrait).
    im = Image.open(path).convert("RGBA")
    sw, sh = im.size
    scale = size / max(sw, sh)
    nw = max(1, int(sw * scale + 0.5))
    nh = max(1, int(sh * scale + 0.5))
    try:
        resample = Image.Resampling.LANCZOS
    except AttributeError:
        resample = Image.LANCZOS  # type: ignore[attr-defined]
    im = im.resize((nw, nh), resample)
    canvas = Image.new("RGBA", (size, size), (*BG_RGB, 0))
    canvas.paste(im, ((size - nw) // 2, (size - nh) // 2), im)
    return canvas


def _brand_font(size: int):
    """Verschnörkelte Marken-Schrift (bundled → System)."""
    from PIL import ImageFont

    bundled = (
        HUB_DIR / "assets" / "fonts" / "Dancing Script.ttf",
        HUB_DIR / "assets" / "fonts" / "AlexBrush-Regular.ttf",
    )
    system = (
        "/usr/share/fonts/truetype/dancingscript/DancingScript-Regular.ttf",
        "/usr/share/fonts/truetype/dancingscript/DancingScript-Bold.ttf",
        "/usr/share/fonts/opentype/dancingscript/DancingScript-Regular.otf",
        "C:/Windows/Fonts/Dancing Script.ttf",
        "C:/Windows/Fonts/AlexBrush-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSerifItalic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
    )
    for path in (*bundled, *system):
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    return ImageFont.load_default()


def _render_brand(w: int, h: int, alpha: float):
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if alpha <= 0.01:
        return img
    draw = ImageDraw.Draw(img)
    a = int(255 * max(0.0, min(1.0, alpha)))
    # Tinte auf Papier
    color = (28, 26, 22, a)
    text = "Traumuhr"
    # groß + verschnörkelt — Marke füllt die Breite (Hero)
    size = 148
    font = _brand_font(size)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    # auf ~90% der Breite skalieren
    if tw > 0 and tw < w * 0.88:
        size = max(size, int(size * (w * 0.90) / tw))
        font = _brand_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    elif tw > w * 0.96:
        size = max(72, int(size * (w * 0.92) / tw))
        font = _brand_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (w - tw) // 2
    y = max(0, (h - th) // 2 - 8)
    soft = (120, 110, 95, max(0, a // 5))
    draw.text((x + 1, y + 2), text, font=font, fill=soft)
    draw.text((x, y), text, font=font, fill=color)
    return img


class ArtisticIntro:
    def __init__(self, root: tk.Tk, *, fullscreen: bool) -> None:
        self.root = root
        self.root.title("Traumuhr")
        self.root.geometry(f"{SCREEN_W}x{SCREEN_H}")
        self.root.configure(bg=BG_HEX)
        self.root.minsize(SCREEN_W, SCREEN_H)
        if fullscreen:
            try:
                self.root.attributes("-fullscreen", True)
            except tk.TclError:
                pass
        try:
            self.root.configure(cursor="none")
        except tk.TclError:
            pass

        self._label = tk.Label(self.root, bg=BG_HEX, borderwidth=0)
        self._label.pack(fill=tk.BOTH, expand=True)
        self._photo: tk.PhotoImage | None = None
        self._portrait = _load_portrait_rgba(420)
        self._t0 = time.perf_counter()
        self._done = False

        self.root.bind("<Escape>", self._skip)
        self.root.bind("<Button-1>", self._skip)
        self.root.bind("<space>", self._skip)
        self.root.after(16, self._tick)

    def _skip(self, _ev=None) -> None:
        if not self._done:
            self._done = True
            self.root.destroy()

    def _to_photo(self, frame):
        """PIL → Tk PhotoImage (ImageTk, sonst PNG-Bytes)."""
        try:
            from PIL import ImageTk

            return ImageTk.PhotoImage(frame.convert("RGB"))
        except Exception:
            from io import BytesIO

            buf = BytesIO()
            frame.convert("RGB").save(buf, format="PNG")
            return tk.PhotoImage(data=buf.getvalue())

    def _compose(self, portrait_a: float, brand_a: float):
        from PIL import Image, ImageDraw, ImageFilter

        frame = Image.new("RGBA", (SCREEN_W, SCREEN_H), (*BG_RGB, 255))
        if self._portrait is not None and portrait_a > 0.01:
            p = self._portrait.copy()
            # weicher warmer Schatten hinter dem Portrait
            if portrait_a > 0.12:
                blob = Image.new("RGBA", (460, 460), (0, 0, 0, 0))
                d = ImageDraw.Draw(blob)
                glow_a = int(40 * portrait_a)
                d.ellipse((30, 30, 429, 429), fill=(70, 55, 40, glow_a))
                blob = blob.filter(ImageFilter.GaussianBlur(36))
                hx = (SCREEN_W - 460) // 2
                hy = 210
                halo = Image.new("RGBA", (SCREEN_W, SCREEN_H), (0, 0, 0, 0))
                halo.paste(blob, (hx, hy), blob)
                frame = Image.alpha_composite(frame, halo)

            if portrait_a < 0.999:
                r, g, b, a = p.split()
                a = a.point(lambda v: int(v * portrait_a))
                p = Image.merge("RGBA", (r, g, b, a))
            px = (SCREEN_W - p.width) // 2
            py = 230
            layer = Image.new("RGBA", (SCREEN_W, SCREEN_H), (0, 0, 0, 0))
            layer.paste(p, (px, py), p)
            frame = Image.alpha_composite(frame, layer)

        brand_h = 260
        brand = _render_brand(SCREEN_W, brand_h, brand_a)
        # Marke unter dem Portrait, Hero-Script
        by = min(SCREEN_H - brand_h - 24, 230 + 400 + 4)
        layer = Image.new("RGBA", (SCREEN_W, SCREEN_H), (0, 0, 0, 0))
        layer.paste(brand, (0, by), brand)
        frame = Image.alpha_composite(frame, layer)

        # dezente Papier-Vignette (Ränder etwas dunkler)
        vig = Image.new("RGBA", (SCREEN_W, SCREEN_H), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vig)
        for i, aa in enumerate((28, 16, 8)):
            m = 10 + i * 24
            vd.rectangle(
                (m, m, SCREEN_W - 1 - m, SCREEN_H - 1 - m),
                outline=(40, 32, 24, aa),
                width=26,
            )
        vig = vig.filter(ImageFilter.GaussianBlur(20))
        frame = Image.alpha_composite(frame, vig)

        return self._to_photo(frame)

    def _tick(self) -> None:
        if self._done:
            return
        t = time.perf_counter() - self._t0
        hold_end = FADE_IN_S + HOLD_S
        end = hold_end + FADE_OUT_S

        if t < FADE_IN_S:
            portrait_a = _ease(t / FADE_IN_S)
            brand_a = _ease(
                max(0.0, (t - BRAND_DELAY_S) / max(0.35, FADE_IN_S - BRAND_DELAY_S))
            )
        elif t < hold_end:
            portrait_a = 1.0
            brand_a = 1.0
        elif t < end:
            u = _ease(1.0 - (t - hold_end) / FADE_OUT_S)
            portrait_a = u
            brand_a = u
        else:
            self._done = True
            self.root.destroy()
            return

        if FADE_IN_S <= t < hold_end:
            breath = 0.98 + 0.02 * math.sin((t - FADE_IN_S) * 0.9)
            portrait_a *= breath

        try:
            self._photo = self._compose(portrait_a, brand_a)
            self._label.configure(image=self._photo)
        except tk.TclError:
            return
        self.root.after(33, self._tick)


def main(argv: list[str] | None = None) -> int:
    import os

    argv = list(sys.argv[1:] if argv is None else argv)
    fullscreen = (
        "--fullscreen" in argv
        or os.environ.get("HUB_FULLSCREEN") == "1"
        or os.environ.get("HUB_CHILD_FULLSCREEN") == "1"
    )
    # Wayland-Kiosk: wie Hub-Menü
    os.environ.setdefault("XCURSOR_THEME", "traum-invisible")
    os.environ.setdefault("XCURSOR_SIZE", "32")
    root = tk.Tk()
    ArtisticIntro(root, fullscreen=fullscreen)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
