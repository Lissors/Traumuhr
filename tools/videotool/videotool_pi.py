#!/usr/bin/env python3
"""
Traumuhr Videotool – Ausschnitt, Loop und Export für das Pi-Zifferblatt.

Ziel: 600×600 MP4 (Portrait-Panel 600×1024, Dial volle Breite), ohne Tonspur.
Standbilder werden als kurze gehaltene MP4 (~2 s) exportiert.
"""
from __future__ import annotations

import shutil
import subprocess
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import threading

import cv2
import numpy as np
from PIL import Image, ImageSequence, ImageTk

OUT_SIZE = 600  # Pi dial native (portrait 600×1024)

try:
    from skimage.metrics import structural_similarity as ssim_fn

    HAS_SSIM = True
except Exception:
    ssim_fn = None
    HAS_SSIM = False

GIF_EXTS = {".gif"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

LOOP_THUMB = 64  # Suche auf kleinem Crop — schnell, robust
LOOP_MIN_GAP_S = 0.75  # kein Nachbar-Frame; mind. ~0.75 s
LOOP_MAX_CANDS = 20
# Absolute Qualität (SSIM 0..1). Darunter kein „guter“ Loop — auch nicht 0↔Ende.
LOOP_SSIM_MIN = 0.78
LOOP_SSIM_SOFT = 0.70  # Anzeige schwacher Kandidaten nur wenn nichts Besseres

# Naht: Ende per Shift/Zoom(+optional Blend) an Start angleichen, im Export speichern
SEAM_SSIM_TARGET = 0.95
SEAM_RAMP_FRAMES = 12  # letzte N Frames: Transition zur angepassten Naht
SEAM_SCORE_SIZE = 128  # Suche schnell; Final-Score auf OUT_SIZE

# Standbild → MP4: gleichen Crop mehrfach schreiben (H.264 braucht >1 Frame)
STILL_HOLD_S = 2.0


def ssim_global(a: np.ndarray, b: np.ndarray, data_range: float = 255.0) -> float:
    """Window-free SSIM fallback (skimage optional)."""
    a64 = a.astype(np.float64)
    b64 = b.astype(np.float64)
    c1 = (0.01 * data_range) ** 2
    c2 = (0.03 * data_range) ** 2
    mu_a = float(a64.mean())
    mu_b = float(b64.mean())
    var_a = float(a64.var())
    var_b = float(b64.var())
    cov = float(((a64 - mu_a) * (b64 - mu_b)).mean())
    num = (2.0 * mu_a * mu_b + c1) * (2.0 * cov + c2)
    den = (mu_a * mu_a + mu_b * mu_b + c1) * (var_a + var_b + c2)
    if den <= 1e-12:
        return 0.0
    return float(num / den)


def similarity_gray(a: np.ndarray, b: np.ndarray) -> float:
    """Higher = more similar. a/b already grayscale same shape. Always SSIM-scale."""
    if a.shape != b.shape:
        return 0.0
    if HAS_SSIM and ssim_fn is not None:
        return float(ssim_fn(a, b, data_range=255))
    return ssim_global(a, b)


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape != b.shape:
        return 0.0
    ga = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY) if a.ndim == 3 else a
    gb = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY) if b.ndim == 3 else b
    return similarity_gray(ga, gb)


def pil_to_bgr(im: Image.Image) -> np.ndarray:
    """RGBA → composite on black, then BGR."""
    if im.mode == "RGBA":
        bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
        im = Image.alpha_composite(bg, im.convert("RGBA")).convert("RGB")
    elif im.mode != "RGB":
        im = im.convert("RGB")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


class VideoToolPi(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Traumuhr Videotool")
        self.geometry("1100x780")
        self.minsize(900, 640)

        self.cap: cv2.VideoCapture | None = None
        self.frames: list[np.ndarray] | None = None  # GIF / in-memory
        self.frame_durations_ms: list[float] | None = None  # GIF per-frame; None = constant fps
        self.path: Path | None = None
        self.n_frames = 0
        self.fps = 15.0
        self.src_w = 0
        self.src_h = 0

        self.cx = 0.0
        self.cy = 0.0
        self.zoom = 1.0
        self.frame_idx = 0
        self.loop_start = 0
        self.loop_end = 0

        self._photo = None
        self._drag_origin = None
        self._busy = False
        self._loop_cands: list[tuple[int, int, float]] = []  # (start, end, score)
        self._playing = False
        self._play_after_id: str | None = None
        self._xfade_after_id: str | None = None
        self._ignore_scrub = False
        self._cap_next_idx = -1  # next sequential VideoCapture index
        # {dx, dy, zm, ssim, blend, base_ssim} — dx/dy in Quell-px, zm = Zoom-Faktor
        self._seam_adjust: dict | None = None

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _has_source(self) -> bool:
        return self.frames is not None or self.cap is not None

    def _release_source(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.frames = None
        self.frame_durations_ms = None
        self._cap_next_idx = -1

    def _read_frame(self, idx: int) -> np.ndarray | None:
        if self.frames is not None:
            if 0 <= idx < len(self.frames):
                return self.frames[idx]
            return None
        if self.cap is None:
            return None
        # Sequentiell lesen (Play) — Seek bei jedem Frame hängt / ist zu langsam
        if self._cap_next_idx == idx:
            ok, frame = self.cap.read()
            if ok:
                self._cap_next_idx = idx + 1
                return frame
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, float(idx))
        ok, frame = self.cap.read()
        if ok:
            self._cap_next_idx = idx + 1
            return frame
        self._cap_next_idx = -1
        return None

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        top = ttk.Frame(self, padding=8)
        top.pack(fill=tk.X)

        ttk.Button(top, text="Video / GIF / Bild öffnen…", command=self.open_media).pack(
            side=tk.LEFT
        )
        ttk.Button(top, text="MP4 exportieren…", command=self.export_mp4).pack(
            side=tk.LEFT, padx=(8, 0)
        )
        self.lbl_file = ttk.Label(top, text="keine Datei", foreground="#555")
        self.lbl_file.pack(side=tk.LEFT, padx=12)

        body = ttk.Frame(self, padding=(8, 0, 8, 8))
        body.pack(fill=tk.BOTH, expand=True)

        canvas_frame = ttk.Frame(body)
        canvas_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(canvas_frame, bg="#1a1a1a", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        # Transport under preview: play + frame scrubber
        transport = ttk.Frame(canvas_frame)
        transport.pack(fill=tk.X, pady=(6, 0))
        self.btn_play = ttk.Button(
            transport, text="▶ Play", width=10, command=self.toggle_play
        )
        self.btn_play.pack(side=tk.LEFT)
        ttk.Button(transport, text="−1", width=4, command=self._step_prev).pack(
            side=tk.LEFT, padx=(4, 0)
        )
        ttk.Button(transport, text="+1", width=4, command=self._step_next).pack(
            side=tk.LEFT, padx=(2, 8)
        )
        self.scale_frame = ttk.Scale(
            transport,
            from_=0,
            to=0,
            orient=tk.HORIZONTAL,
            command=self._on_scrub,
        )
        self.scale_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.lbl_frame = ttk.Label(transport, text="0 / 0", width=12)
        self.lbl_frame.pack(side=tk.LEFT, padx=(8, 0))

        # Rechte Spalte: Export unten fix, Rest scrollbar
        side_outer = ttk.Frame(body, width=300)
        side_outer.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))
        side_outer.pack_propagate(False)

        export_bar = ttk.Frame(side_outer, padding=(0, 6, 0, 0))
        export_bar.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Separator(export_bar, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(0, 6))
        ttk.Label(export_bar, text="Export MP4", font=("", 10, "bold")).pack(
            anchor=tk.W
        )
        exp = ttk.Frame(export_bar)
        exp.pack(fill=tk.X, pady=2)
        ttk.Label(exp, text="FPS").grid(row=0, column=0, sticky=tk.W)
        self.var_fps = tk.StringVar(value="15")
        ttk.Entry(exp, textvariable=self.var_fps, width=8).grid(
            row=0, column=1, sticky=tk.W, padx=4
        )
        ttk.Label(
            export_bar,
            text=f"{OUT_SIZE}×{OUT_SIZE}, ohne Audio",
            foreground="#555",
        ).pack(anchor=tk.W)
        ttk.Button(
            export_bar, text="MP4 exportieren…", command=self.export_mp4
        ).pack(fill=tk.X, pady=(4, 0))

        scroll_wrap = ttk.Frame(side_outer)
        scroll_wrap.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        side_canvas = tk.Canvas(scroll_wrap, highlightthickness=0, width=280)
        side_sb = ttk.Scrollbar(
            scroll_wrap, orient=tk.VERTICAL, command=side_canvas.yview
        )
        side_canvas.configure(yscrollcommand=side_sb.set)
        side_sb.pack(side=tk.RIGHT, fill=tk.Y)
        side_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        side = ttk.Frame(side_canvas)
        side_win = side_canvas.create_window((0, 0), window=side, anchor=tk.NW)

        def _side_sync_scroll(_event=None) -> None:
            side_canvas.configure(scrollregion=side_canvas.bbox("all"))
            side_canvas.itemconfigure(side_win, width=side_canvas.winfo_width())

        side.bind("<Configure>", _side_sync_scroll)
        side_canvas.bind("<Configure>", _side_sync_scroll)

        def _side_wheel(event) -> None:
            if getattr(event, "delta", 0):
                side_canvas.yview_scroll(int(-event.delta / 120), "units")
            elif getattr(event, "num", None) == 4:
                side_canvas.yview_scroll(-1, "units")
            elif getattr(event, "num", None) == 5:
                side_canvas.yview_scroll(1, "units")

        def _bind_side_wheel(widget) -> None:
            widget.bind("<MouseWheel>", _side_wheel)
            widget.bind("<Button-4>", _side_wheel)
            widget.bind("<Button-5>", _side_wheel)
            for child in widget.winfo_children():
                _bind_side_wheel(child)

        ttk.Label(side, text="Ausschnitt", font=("", 10, "bold")).pack(anchor=tk.W)
        grid = ttk.Frame(side)
        grid.pack(fill=tk.X, pady=4)

        self.var_x = tk.StringVar(value="0")
        self.var_y = tk.StringVar(value="0")
        self.var_zoom = tk.StringVar(value="1.00")
        for i, (lab, var) in enumerate(
            (("Mitte X", self.var_x), ("Mitte Y", self.var_y), ("Zoom", self.var_zoom))
        ):
            ttk.Label(grid, text=lab).grid(row=i, column=0, sticky=tk.W, pady=2)
            e = ttk.Entry(grid, textvariable=var, width=10)
            e.grid(row=i, column=1, sticky=tk.W, pady=2, padx=4)
            e.bind("<Return>", lambda _e: self.apply_xy_zoom())
        ttk.Label(
            side,
            text=f"Zoom 1 = kurze Seite → {OUT_SIZE}²\n"
            "Zoom > 1 = näher. Aufrecht für Portrait-Panel.",
            foreground="#555",
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 2))
        ttk.Button(side, text="Übernehmen", command=self.apply_xy_zoom).pack(
            anchor=tk.W, pady=(0, 4)
        )
        self.lbl_scale = ttk.Label(side, text="", foreground="#555")
        self.lbl_scale.pack(anchor=tk.W, pady=(0, 4))

        ttk.Separator(side, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)

        ttk.Label(side, text="Loop", font=("", 10, "bold")).pack(anchor=tk.W)
        loop_fr = ttk.Frame(side)
        loop_fr.pack(fill=tk.X, pady=4)
        ttk.Label(loop_fr, text="Start").grid(row=0, column=0, sticky=tk.W)
        self.sp_start = ttk.Spinbox(
            loop_fr, from_=0, to=0, width=8, command=self._sync_loop_vars
        )
        self.sp_start.grid(row=0, column=1, padx=4)
        ttk.Label(loop_fr, text="Ende").grid(row=1, column=0, sticky=tk.W)
        self.sp_end = ttk.Spinbox(
            loop_fr, from_=0, to=0, width=8, command=self._sync_loop_vars
        )
        self.sp_end.grid(row=1, column=1, padx=4)
        self.lbl_sim = ttk.Label(side, text="Ähnlichkeit: –")
        self.lbl_sim.pack(anchor=tk.W, pady=2)
        ttk.Button(
            side, text="Loop suchen (Start…Ende)", command=self.find_loop_end
        ).pack(fill=tk.X, pady=4)
        ttk.Button(
            side,
            text="Ende an Start anpassen (≥0,95)",
            command=self.align_seam_end,
        ).pack(fill=tk.X, pady=(0, 2))
        ttk.Button(
            side,
            text="Naht-Vorschau (Ende→Start)",
            command=self.preview_seam_xfade,
        ).pack(fill=tk.X, pady=(0, 2))
        self.var_seam_export = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            side,
            text="Naht-Anpassung im Export",
            variable=self.var_seam_export,
        ).pack(anchor=tk.W, pady=(0, 2))
        self.lbl_seam = ttk.Label(side, text="Naht: –", foreground="#555")
        self.lbl_seam.pack(anchor=tk.W, pady=(0, 4))

        ttk.Label(
            side,
            text="Loop/Naht-SSIM nur im gelben\n"
            "Ausschnitt (nicht Vollbild).\n"
            "Ende anpassen = Shift/Zoom (+Blend)\n"
            "im Ausschnitt → Export-Ramp.",
            foreground="#555",
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 4))

        ttk.Label(side, text="Kandidaten (Doppelklick = wählen)").pack(
            anchor=tk.W, pady=(4, 2)
        )
        cand_fr = ttk.Frame(side)
        cand_fr.pack(fill=tk.X, expand=False)
        self.lst_cand = tk.Listbox(
            cand_fr, height=5, exportselection=False, font=("Consolas", 9)
        )
        sb = ttk.Scrollbar(cand_fr, orient=tk.VERTICAL, command=self.lst_cand.yview)
        self.lst_cand.configure(yscrollcommand=sb.set)
        self.lst_cand.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.lst_cand.bind("<Double-Button-1>", self._on_cand_activate)
        self.lst_cand.bind("<<ListboxSelect>>", self._on_cand_select)
        ttk.Button(
            side, text="Ausgewählten übernehmen", command=self._apply_selected_cand
        ).pack(fill=tk.X, pady=4)

        _bind_side_wheel(side)
        _bind_side_wheel(side_canvas)

        self.status = ttk.Label(
            self, text="Bereit.", relief=tk.SUNKEN, anchor=tk.W, padding=4
        )
        self.status.pack(fill=tk.X, side=tk.BOTTOM)

    # -------------------------------------------------------------- media I/O
    def open_media(self) -> None:
        p = filedialog.askopenfilename(
            title="Video, GIF oder Bild öffnen",
            filetypes=[
                (
                    "Medien",
                    "*.mp4 *.mov *.avi *.mkv *.webm *.m4v *.gif "
                    "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff",
                ),
                ("Bilder", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"),
                ("GIF", "*.gif"),
                ("Video", "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                ("Alle Dateien", "*.*"),
            ],
        )
        if not p:
            return
        self._load_media(Path(p))

    def _load_media(self, path: Path) -> None:
        ext = path.suffix.lower()
        if ext in GIF_EXTS:
            self._load_gif(path)
        elif ext in IMAGE_EXTS:
            self._load_image(path)
        else:
            self._load_video(path)

    def _finish_load(self, path: Path) -> None:
        self._stop_play()
        self.path = path
        self.frame_idx = 0
        self.loop_start = 0
        self.loop_end = max(0, self.n_frames - 1)
        self.zoom = 1.0
        self.cx = self.src_w * 0.5
        self.cy = self.src_h * 0.5
        self._sync_xy_fields()

        self.scale_frame.configure(to=max(0, self.n_frames - 1))
        self.sp_start.configure(to=max(0, self.n_frames - 1))
        self.sp_end.configure(to=max(0, self.n_frames - 1))
        self.sp_start.set(0)
        self.sp_end.set(self.loop_end)
        self.lst_cand.delete(0, tk.END)
        self._loop_cands = []
        self._clear_seam_adjust()
        self.var_fps.set(f"{self.fps:.2f}".rstrip("0").rstrip(".") or "15")

        short = min(self.src_w, self.src_h)
        note = ""
        if short < OUT_SIZE:
            note = f"  |  Quelle < {OUT_SIZE} → Upscale ×{OUT_SIZE / short:.2f}"
        if self.n_frames <= 1:
            note += f"  |  Standbild → Export ~{STILL_HOLD_S:.0f}s MP4"
            frames_txt = "1 Standbild"
        else:
            frames_txt = f"{self.n_frames} frames"
        self.lbl_file.configure(
            text=f"{path.name}  ({self.src_w}×{self.src_h}, "
            f"{frames_txt}, {self.fps:.1f} fps){note}"
        )
        self._update_scale_label()
        self.status.configure(text=f"Geladen: {path}")
        self.goto_frame(0)

    def _load_gif(self, path: Path) -> None:
        try:
            im = Image.open(path)
        except Exception as e:
            messagebox.showerror("Fehler", f"Kann GIF nicht öffnen:\n{path}\n{e}")
            return
        frames: list[np.ndarray] = []
        durations: list[int] = []
        try:
            for frame in ImageSequence.Iterator(im):
                frames.append(pil_to_bgr(frame.copy()))
                d = frame.info.get("duration", None)
                durations.append(int(d) if d and int(d) > 0 else 100)
        except Exception as e:
            messagebox.showerror("Fehler", f"GIF-Frames lesen fehlgeschlagen:\n{e}")
            return
        if not frames:
            messagebox.showerror("Fehler", "GIF enthält keine Frames.")
            return

        self._release_source()
        self.frames = frames
        self.frame_durations_ms = [float(d) for d in durations]
        self.n_frames = len(frames)
        avg_ms = sum(durations) / len(durations)
        self.fps = 1000.0 / avg_ms if avg_ms > 0 else 15.0
        self.src_h, self.src_w = frames[0].shape[:2]
        self._finish_load(path)

    def _load_image(self, path: Path) -> None:
        """Single still → one in-memory frame (export duplicates for MP4)."""
        try:
            im = Image.open(path)
            im.load()
        except Exception as e:
            messagebox.showerror("Fehler", f"Kann Bild nicht öffnen:\n{path}\n{e}")
            return
        try:
            bgr = pil_to_bgr(im)
        except Exception as e:
            messagebox.showerror("Fehler", f"Bild lesen fehlgeschlagen:\n{e}")
            return
        if bgr is None or bgr.size == 0:
            messagebox.showerror("Fehler", "Bild ist leer.")
            return
        self._set_still_frames([bgr], fps=15.0)
        self._finish_load(path)

    def _set_still_frames(self, frames: list[np.ndarray], fps: float = 15.0) -> None:
        self._release_source()
        self.frames = frames
        self.frame_durations_ms = None
        self.n_frames = len(frames)
        self.fps = float(fps) if fps > 1e-3 else 15.0
        self.src_h, self.src_w = frames[0].shape[:2]

    def _load_video(self, path: Path) -> None:
        self._release_source()
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            if path.suffix.lower() in IMAGE_EXTS:
                self._load_image(path)
                return
            messagebox.showerror("Fehler", f"Kann Video nicht öffnen:\n{path}")
            return
        n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 15.0)
        if fps <= 1e-3:
            fps = 15.0
        src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.release()
            messagebox.showerror("Fehler", f"Keine Frames lesbar:\n{path}")
            return
        # OpenCV reports 0 frames for many stills / some codecs
        if n_frames <= 1:
            cap.release()
            self._set_still_frames([frame], fps=fps)
            self._finish_load(path)
            return
        self.cap = cap
        self.frame_durations_ms = None
        self.n_frames = n_frames
        self.fps = fps
        self.src_w = src_w or int(frame.shape[1])
        self.src_h = src_h or int(frame.shape[0])
        # rewind so _read_frame(0) works after our probe read
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        self._cap_next_idx = 0
        self._finish_load(path)

    def _src_side(self) -> float:
        return self._src_side_for(self.zoom)

    def _src_side_for(self, zoom: float) -> float:
        short = float(min(self.src_w, self.src_h))
        z = max(0.25, float(zoom))
        return max(4.0, short / z)

    def _clamp_center(self) -> None:
        side = self._src_side()
        half = side * 0.5
        if side <= self.src_w:
            self.cx = float(np.clip(self.cx, half, self.src_w - half))
        else:
            self.cx = self.src_w * 0.5
        if side <= self.src_h:
            self.cy = float(np.clip(self.cy, half, self.src_h - half))
        else:
            self.cy = self.src_h * 0.5

    def _sync_xy_fields(self) -> None:
        self.var_x.set(f"{self.cx:.1f}")
        self.var_y.set(f"{self.cy:.1f}")
        self.var_zoom.set(f"{self.zoom:.2f}")

    def _update_scale_label(self) -> None:
        if self.src_w <= 0:
            self.lbl_scale.configure(text="")
            return
        side = self._src_side()
        factor = OUT_SIZE / side
        self.lbl_scale.configure(
            text=f"Ausschnitt {side:.0f}×{side:.0f} px → "
            f"{OUT_SIZE}×{OUT_SIZE}  (×{factor:.2f})"
        )

    def _sync_crop_from_fields(self) -> bool:
        """Apply Mitte X/Y/Zoom from entries into self (before loop/seam)."""
        if not self._has_source():
            return False
        try:
            self.cx = float(self.var_x.get().replace(",", "."))
            self.cy = float(self.var_y.get().replace(",", "."))
            self.zoom = max(0.25, float(self.var_zoom.get().replace(",", ".")))
        except ValueError:
            messagebox.showwarning("Eingabe", "Mitte X / Y / Zoom müssen Zahlen sein.")
            return False
        self._clamp_center()
        self._sync_xy_fields()
        self._update_scale_label()
        return True

    def _crop_snapshot(self) -> tuple[float, float, float]:
        """Frozen Ausschnitt for workers (SSIM nur hier, nicht Vollbild)."""
        return (float(self.cx), float(self.cy), float(self.zoom))

    def apply_xy_zoom(self) -> None:
        if not self._sync_crop_from_fields():
            return
        self._clear_seam_adjust()
        self.redraw()

    def _clear_seam_adjust(self) -> None:
        self._seam_adjust = None
        if hasattr(self, "lbl_seam"):
            self.lbl_seam.configure(text="Naht: –")

    def _sync_loop_vars(self) -> None:
        try:
            self.loop_start = int(self.sp_start.get())
            self.loop_end = int(self.sp_end.get())
        except Exception:
            pass

    # ----------------------------------------------------------- frame / draw
    def goto_frame(self, idx: int) -> None:
        if not self._has_source() or self.n_frames <= 0:
            return
        idx = int(np.clip(idx, 0, self.n_frames - 1))
        frame = self._read_frame(idx)
        if frame is None:
            self.status.configure(text=f"Frame {idx} nicht lesbar")
            return
        self.frame_idx = idx
        self._current_bgr = frame
        # scale.set() fires command= — ignore so Play nicht sofort stoppt
        self._ignore_scrub = True
        try:
            self.scale_frame.set(idx)
        finally:
            self._ignore_scrub = False
        self.lbl_frame.configure(text=f"{idx} / {self.n_frames - 1}")
        self.redraw()

    def _on_scrub(self, _val: str) -> None:
        if self._ignore_scrub:
            return
        if not self._has_source() or self._busy:
            return
        if self._playing:
            self._stop_play()
        self._stop_xfade()
        idx = int(float(self.scale_frame.get()))
        if idx != self.frame_idx:
            self.goto_frame(idx)

    def _source_fps(self) -> float:
        return self.fps if self.fps > 0 else 15.0

    def _frame_delay_ms(self, idx: int) -> float:
        """Display duration of frame idx (GIF per-frame or 1000/source-fps)."""
        if self.frame_durations_ms and 0 <= idx < len(self.frame_durations_ms):
            d = self.frame_durations_ms[idx]
            if d > 0:
                return max(10.0, float(d))  # GIF oft 0/sehr klein → UI-Spin vermeiden
        return max(10.0, 1000.0 / self._source_fps())

    def _loop_range(self) -> tuple[int, int]:
        self._sync_loop_vars()
        start = int(np.clip(self.loop_start, 0, max(0, self.n_frames - 1)))
        end = int(np.clip(self.loop_end, 0, max(0, self.n_frames - 1)))
        if end < start:
            end = start
        return start, end

    def toggle_play(self) -> None:
        if self._playing:
            self._stop_play()
        else:
            self._start_play()

    def _start_play(self) -> None:
        if not self._has_source() or self.n_frames < 1 or self._busy:
            return
        self._stop_xfade()
        self._playing = True
        self.btn_play.configure(text="⏸ Pause")
        start, end = self._loop_range()
        if self.frame_idx < start or self.frame_idx > end:
            self.goto_frame(start)
        delay = self._frame_delay_ms(self.frame_idx)
        self.status.configure(
            text=f"Play {start}…{end} @ Quelltempo {self._source_fps():.2f} fps"
        )
        self._play_after_id = self.after(int(round(delay)), self._play_tick)

    def _stop_play(self) -> None:
        self._playing = False
        if self._play_after_id is not None:
            try:
                self.after_cancel(self._play_after_id)
            except Exception:
                pass
            self._play_after_id = None
        if hasattr(self, "btn_play"):
            self.btn_play.configure(text="▶ Play")

    def _stop_xfade(self) -> None:
        if self._xfade_after_id is not None:
            try:
                self.after_cancel(self._xfade_after_id)
            except Exception:
                pass
            self._xfade_after_id = None
        self._xfade_a = None
        self._xfade_b = None

    def preview_seam_xfade(self) -> None:
        """Once: soft crossfade dial crop end → start (uses seam adjust if set)."""
        if not self._has_source() or self.n_frames < 1 or self._busy:
            return
        if not self._sync_crop_from_fields():
            return
        self._stop_play()
        self._stop_xfade()
        start, end = self._loop_range()
        if end <= start:
            self.status.configure(text="Überblenden: Start/Ende ungültig")
            return
        fe = self._read_frame(end)
        fs = self._read_frame(start)
        if fe is None or fs is None:
            self.status.configure(text="Überblenden: Frames nicht lesbar")
            return
        cx, cy, zm = self._crop_snapshot()
        # Nur Dial-Ausschnitt (wie Export), nie Vollbild
        crop_s = self.extract_crop(fs, cx, cy, zm)
        if self._seam_adjust:
            crop_e = self._seam_end_crop(
                fe, t=1.0, start_crop=crop_s, base_cx=cx, base_cy=cy, base_zm=zm
            )
            note = "Ausschnitt + Naht"
        else:
            crop_e = self.extract_crop(fe, cx, cy, zm)
            note = "nur Ausschnitt"
        self._xfade_a = crop_e
        self._xfade_b = crop_s
        self._xfade_start_idx = start
        self._xfade_t = 0.0
        duration_ms = 1600
        steps = 48
        self._xfade_dt = 1.0 / float(steps)
        self._xfade_delay_ms = max(16, int(round(duration_ms / steps)))
        self.status.configure(
            text=f"Naht-Vorschau {end} → {start} (~1,6 s, {note})"
        )
        self._xfade_tick()

    @staticmethod
    def _smoothstep(t: float) -> float:
        t = max(0.0, min(1.0, float(t)))
        return t * t * (3.0 - 2.0 * t)

    def _xfade_tick(self) -> None:
        self._xfade_after_id = None
        if self._xfade_a is None or self._xfade_b is None:
            return
        t = float(self._xfade_t)
        u = self._smoothstep(t)
        if t >= 1.0 - 1e-6:
            start = int(getattr(self, "_xfade_start_idx", self.loop_start))
            self._show_dial_preview(self._xfade_b)
            self._stop_xfade()
            self.goto_frame(start)
            self.status.configure(text=f"Naht-Vorschau fertig → Frame {start}")
            return
        blend = cv2.addWeighted(self._xfade_a, 1.0 - u, self._xfade_b, u, 0.0)
        self._show_dial_preview(blend)
        self._xfade_t = min(1.0, t + self._xfade_dt)
        self._xfade_after_id = self.after(self._xfade_delay_ms, self._xfade_tick)

    def _show_dial_preview(self, bgr_600: np.ndarray) -> None:
        """Show a dial crop centered on the canvas (Pi-Naht-Ansicht)."""
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        side = min(cw, ch)
        ox = (cw - side) // 2
        oy = (ch - side) // 2
        rgb = cv2.cvtColor(bgr_600, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb).resize((side, side), Image.Resampling.BILINEAR)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(ox, oy, anchor=tk.NW, image=self._photo)

    def align_seam_end(self) -> None:
        """Shift/zoom (+blend) last loop frame toward first until SSIM≥0.95."""
        if not self._has_source() or self.n_frames < 2 or self._busy:
            return
        if not self._sync_crop_from_fields():
            return
        self._stop_play()
        self._stop_xfade()
        start, end = self._loop_range()
        if end <= start:
            messagebox.showwarning("Naht", "Loop-Ende muss größer als Start sein.")
            return
        crop = self._crop_snapshot()
        self._busy = True
        self.status.configure(
            text=f"Naht: Ausschnitt anpassen… (x={crop[0]:.0f} y={crop[1]:.0f} z={crop[2]:.2f})"
        )
        threading.Thread(
            target=self._align_seam_worker,
            args=(start, end, crop),
            daemon=True,
        ).start()

    def _align_seam_worker(
        self, start: int, end: int, crop: tuple[float, float, float]
    ) -> None:
        try:
            base_cx, base_cy, base_zm = crop
            fe = self._read_frame(end)
            fs = self._read_frame(start)
            if fe is None or fs is None:
                raise RuntimeError("Frames nicht lesbar")

            # SSIM ausschließlich auf Dial-Ausschnitt (wie Export)
            ref = self.extract_crop(fs, base_cx, base_cy, base_zm)
            base = self.extract_crop(fe, base_cx, base_cy, base_zm)
            base_ssim = similarity(base, ref)

            def score_at(dx: float, dy: float, zm: float) -> float:
                crop_img = self.extract_crop(
                    fe, base_cx + dx, base_cy + dy, base_zm * zm
                )
                small_a = cv2.resize(
                    crop_img,
                    (SEAM_SCORE_SIZE, SEAM_SCORE_SIZE),
                    interpolation=cv2.INTER_AREA,
                )
                small_b = cv2.resize(
                    ref, (SEAM_SCORE_SIZE, SEAM_SCORE_SIZE), interpolation=cv2.INTER_AREA
                )
                return similarity(small_a, small_b)

            side0 = self._src_side_for(base_zm)
            max_shift = max(8.0, side0 * 0.14)
            best_dx, best_dy, best_zm = 0.0, 0.0, 1.0
            best_s = score_at(0.0, 0.0, 1.0)

            # Grob → fein (Verschiebung/Zoom relativ zum gewählten Ausschnitt)
            for step_frac, n_pos, n_zm in (
                (1.0, 9, 9),
                (0.35, 7, 7),
                (0.12, 7, 5),
            ):
                span = max_shift * step_frac
                z_span = 0.14 * step_frac
                for zm in np.linspace(best_zm - z_span, best_zm + z_span, n_zm):
                    zm = float(np.clip(zm, 0.75, 1.35))
                    for dy in np.linspace(best_dy - span, best_dy + span, n_pos):
                        for dx in np.linspace(best_dx - span, best_dx + span, n_pos):
                            s = score_at(float(dx), float(dy), zm)
                            if s > best_s:
                                best_s = s
                                best_dx, best_dy, best_zm = float(dx), float(dy), zm
                self.after(
                    0,
                    lambda s=best_s: self.status.configure(
                        text=f"Naht-Suche (Ausschnitt)… best SSIM={s:.4f}"
                    ),
                )

            adj = self.extract_crop(
                fe, base_cx + best_dx, base_cy + best_dy, base_zm * best_zm
            )
            final_s = similarity(adj, ref)
            blend = 0.0
            if final_s < SEAM_SSIM_TARGET:
                lo, hi = 0.0, 0.55
                best_blend, best_bs = 0.0, final_s
                for _ in range(14):
                    mid = 0.5 * (lo + hi)
                    mixed = cv2.addWeighted(adj, 1.0 - mid, ref, mid, 0.0)
                    s = similarity(mixed, ref)
                    if s > best_bs:
                        best_bs, best_blend = s, mid
                    if s >= SEAM_SSIM_TARGET:
                        hi = mid
                    else:
                        lo = mid
                blend = best_blend
                final_s = best_bs
                if final_s >= SEAM_SSIM_TARGET:
                    lo, hi = 0.0, blend
                    for _ in range(12):
                        mid = 0.5 * (lo + hi)
                        mixed = cv2.addWeighted(adj, 1.0 - mid, ref, mid, 0.0)
                        if similarity(mixed, ref) >= SEAM_SSIM_TARGET:
                            hi = mid
                            blend = mid
                        else:
                            lo = mid
                    mixed = cv2.addWeighted(adj, 1.0 - blend, ref, blend, 0.0)
                    final_s = similarity(mixed, ref)

            result = {
                "dx": best_dx,
                "dy": best_dy,
                "zm": best_zm,
                "blend": float(blend),
                "ssim": float(final_s),
                "base_ssim": float(base_ssim),
                "start": int(start),
                "end": int(end),
                "cx": base_cx,
                "cy": base_cy,
                "zoom": base_zm,
            }
            self.after(0, lambda r=result: self._align_seam_done(True, r, ""))
        except Exception as e:
            self.after(0, lambda: self._align_seam_done(False, None, str(e)))

    def _align_seam_done(
        self, ok: bool, result: dict | None, err: str
    ) -> None:
        self._busy = False
        if not ok or result is None:
            self.status.configure(text=f"Naht-Anpassung fehlgeschlagen: {err}")
            messagebox.showerror("Naht", err or "Unbekannter Fehler")
            return
        self._seam_adjust = result
        s = result["ssim"]
        base = result["base_ssim"]
        ok_txt = "✓" if s >= SEAM_SSIM_TARGET else "⚠"
        self.lbl_seam.configure(
            text=(
                f"Naht: {ok_txt} SSIM {base:.3f}→{s:.3f}  "
                f"Δx={result['dx']:.1f} Δy={result['dy']:.1f} "
                f"×{result['zm']:.3f} blend={result['blend']:.2f}"
            )
        )
        self.status.configure(
            text=(
                f"Naht angepasst: SSIM {s:.4f} "
                f"(Ziel ≥{SEAM_SSIM_TARGET:.2f}). Im Export aktiv."
            )
        )
        # Sofort Dial-Naht zeigen
        self.preview_seam_xfade()

    def _seam_end_crop(
        self,
        end_bgr: np.ndarray,
        t: float,
        start_crop: np.ndarray | None = None,
        base_cx: float | None = None,
        base_cy: float | None = None,
        base_zm: float | None = None,
    ) -> np.ndarray:
        """Crop of end frame with seam transform; t=0 normal, t=1 full adjust."""
        t = self._smoothstep(max(0.0, min(1.0, float(t))))
        seam = self._seam_adjust
        cx = float(self.cx if base_cx is None else base_cx)
        cy = float(self.cy if base_cy is None else base_cy)
        zm = float(self.zoom if base_zm is None else base_zm)
        if seam is not None:
            cx = float(seam.get("cx", cx))
            cy = float(seam.get("cy", cy))
            zm = float(seam.get("zoom", zm))
        if not seam or t <= 1e-9:
            return self.extract_crop(end_bgr, cx, cy, zm)
        dx = float(seam["dx"]) * t
        dy = float(seam["dy"]) * t
        zmul = 1.0 + (float(seam["zm"]) - 1.0) * t
        crop = self.extract_crop(end_bgr, cx + dx, cy + dy, zm * zmul)
        blend = float(seam.get("blend", 0.0)) * t
        if blend > 1e-6 and start_crop is not None:
            crop = cv2.addWeighted(crop, 1.0 - blend, start_crop, blend, 0.0)
        return crop

    def _export_loop_crop(
        self,
        idx: int,
        start: int,
        end: int,
        start_crop: np.ndarray | None,
        fr: np.ndarray,
        use_seam: bool,
    ) -> np.ndarray:
        if not use_seam or self._seam_adjust is None or start_crop is None:
            return self.extract_crop(fr)
        ramp = min(SEAM_RAMP_FRAMES, max(1, end - start))
        dist = end - idx
        if dist >= ramp:
            return self.extract_crop(fr)
        if ramp <= 1:
            t = 1.0
        else:
            t = 1.0 - float(dist) / float(ramp - 1)
        return self._seam_end_crop(fr, t=t, start_crop=start_crop)

    def _play_tick(self) -> None:
        self._play_after_id = None
        if not self._playing or not self._has_source() or self._busy:
            self._stop_play()
            return
        t0 = time.perf_counter()
        start, end = self._loop_range()
        nxt = self.frame_idx + 1
        if nxt > end:
            nxt = start
        self.goto_frame(nxt)
        # Genau 1 Frame / Tick — kein Catch-up (sonst friert UI bei langsamem Seek ein)
        target = self._frame_delay_ms(self.frame_idx) / 1000.0
        elapsed = time.perf_counter() - t0
        delay_ms = max(1, int(round((target - elapsed) * 1000.0)))
        if self._playing:
            self._play_after_id = self.after(delay_ms, self._play_tick)

    def _step_prev(self) -> None:
        if not self._has_source() or self._busy:
            return
        self._stop_play()
        self._stop_xfade()
        start, end = self._loop_range()
        nxt = self.frame_idx - 1
        if nxt < start:
            nxt = end
        self.goto_frame(nxt)

    def _step_next(self) -> None:
        if not self._has_source() or self._busy:
            return
        self._stop_play()
        self._stop_xfade()
        start, end = self._loop_range()
        nxt = self.frame_idx + 1
        if nxt > end:
            nxt = start
        self.goto_frame(nxt)

    def extract_crop(
        self,
        bgr: np.ndarray,
        cx: float | None = None,
        cy: float | None = None,
        zoom: float | None = None,
    ) -> np.ndarray:
        cx_v = self.cx if cx is None else float(cx)
        cy_v = self.cy if cy is None else float(cy)
        zoom_v = self.zoom if zoom is None else max(0.25, float(zoom))
        side = self._src_side_for(zoom_v)
        half = side * 0.5
        x0 = cx_v - half
        y0 = cy_v - half
        out = np.zeros((OUT_SIZE, OUT_SIZE, 3), dtype=np.uint8)

        ix0 = int(np.floor(x0))
        iy0 = int(np.floor(y0))
        ix1 = int(np.ceil(x0 + side))
        iy1 = int(np.ceil(y0 + side))

        sx0 = max(0, ix0)
        sy0 = max(0, iy0)
        sx1 = min(self.src_w, ix1)
        sy1 = min(self.src_h, iy1)
        if sx1 <= sx0 or sy1 <= sy0:
            return out

        patch = bgr[sy0:sy1, sx0:sx1]
        canvas = np.zeros(
            (max(1, int(np.ceil(side))), max(1, int(np.ceil(side))), 3),
            dtype=np.uint8,
        )
        dx = sx0 - ix0
        dy = sy0 - iy0
        ph, pw = patch.shape[:2]
        ch, cw = canvas.shape[:2]
        if dy < ch and dx < cw:
            paste_h = min(ph, ch - max(0, dy))
            paste_w = min(pw, cw - max(0, dx))
            py0 = max(0, dy)
            px0 = max(0, dx)
            if paste_h > 0 and paste_w > 0:
                canvas[py0 : py0 + paste_h, px0 : px0 + paste_w] = patch[
                    :paste_h, :paste_w
                ]

        interp = cv2.INTER_AREA if side >= OUT_SIZE else cv2.INTER_CUBIC
        return cv2.resize(canvas, (OUT_SIZE, OUT_SIZE), interpolation=interp)

    def redraw(self) -> None:
        if not hasattr(self, "_current_bgr"):
            self.canvas.delete("all")
            return
        bgr = self._current_bgr
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        scale = min(cw / self.src_w, ch / self.src_h)
        dw = max(1, int(self.src_w * scale))
        dh = max(1, int(self.src_h * scale))
        ox = (cw - dw) // 2
        oy = (ch - dh) // 2
        self._view = (ox, oy, scale, dw, dh)

        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb).resize((dw, dh), Image.Resampling.BILINEAR)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(ox, oy, anchor=tk.NW, image=self._photo)

        side = self._src_side()
        half = side * 0.5
        x0 = ox + (self.cx - half) * scale
        y0 = oy + (self.cy - half) * scale
        x1 = ox + (self.cx + half) * scale
        y1 = oy + (self.cy + half) * scale
        self.canvas.create_rectangle(x0, y0, x1, y1, outline="#ffcc00", width=2)
        self.canvas.create_line(x0, y0, x1, y1, fill="#ffcc00", width=1)
        self.canvas.create_line(x1, y0, x0, y1, fill="#ffcc00", width=1)
        cx = (x0 + x1) * 0.5
        cy = (y0 + y1) * 0.5
        self.canvas.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, outline="#fff", width=1)

    # --------------------------------------------------------------- mouse
    def _on_press(self, ev) -> None:
        if not self._has_source() or not hasattr(self, "_view"):
            return
        self._drag_origin = (ev.x, ev.y, self.cx, self.cy)

    def _on_drag(self, ev) -> None:
        if not self._drag_origin or not hasattr(self, "_view"):
            return
        mx0, my0, cx0, cy0 = self._drag_origin
        _ox, _oy, scale, _dw, _dh = self._view
        if scale <= 0:
            return
        self.cx = cx0 + (ev.x - mx0) / scale
        self.cy = cy0 + (ev.y - my0) / scale
        self._clamp_center()
        self._sync_xy_fields()
        self._update_scale_label()
        self.redraw()

    def _on_release(self, _ev) -> None:
        self._drag_origin = None

    # ----------------------------------------------------------- loop find
    def find_loop_end(self) -> None:
        if not self._has_source() or self.n_frames < 4:
            return
        if self._busy:
            return
        if not self._sync_crop_from_fields():
            return
        self._stop_play()
        self._sync_loop_vars()
        win_a = int(np.clip(self.loop_start, 0, self.n_frames - 1))
        win_b = int(np.clip(self.loop_end, 0, self.n_frames - 1))
        if win_b < win_a:
            win_a, win_b = win_b, win_a
        min_gap = max(3, int(round(self._source_fps() * LOOP_MIN_GAP_S)))
        if win_b - win_a < min_gap:
            messagebox.showwarning(
                "Loop",
                f"Fenster zu klein ({win_a}…{win_b}).\n"
                f"Mindestens {min_gap} Frames Abstand nötig.\n"
                "Start/Ende im Spinbox weiter aufziehen.",
            )
            return
        crop = self._crop_snapshot()
        self._busy = True
        self.lst_cand.delete(0, tk.END)
        self._loop_cands = []
        self.status.configure(
            text=(
                f"Loop-Suche im Ausschnitt "
                f"(x={crop[0]:.0f} y={crop[1]:.0f} z={crop[2]:.2f}), "
                f"Frames {win_a}…{win_b}…"
            )
        )
        threading.Thread(
            target=self._find_loop_worker,
            args=(win_a, win_b, crop),
            daemon=True,
        ).start()

    def _find_loop_worker(
        self, win_a: int, win_b: int, crop: tuple[float, float, float]
    ) -> None:
        try:
            cx, cy, zm = crop
            fps = self._source_fps()
            min_gap = max(3, int(round(fps * LOOP_MIN_GAP_S)))
            # Lokale Indizes 0..nw-1 ↔ globale Frames win_a..win_b
            nw = win_b - win_a + 1
            if nw <= min_gap + 1:
                self.after(
                    0,
                    lambda: self._find_done_err(
                        f"Fenster {win_a}…{win_b} zu kurz für Mindestabstand "
                        f"({min_gap} Frames)."
                    ),
                )
                return

            thumbs: list[np.ndarray] = []
            for li, gi in enumerate(range(win_a, win_b + 1)):
                fr = self._read_frame(gi)
                if fr is None:
                    self.after(
                        0,
                        lambda gi=gi: self._find_done_err(f"Frame {gi} nicht lesbar"),
                    )
                    return
                # Nur gelber Ausschnitt → Thumb (kein Vollbild-SSIM)
                dial = self.extract_crop(fr, cx, cy, zm)
                small = cv2.resize(
                    dial, (LOOP_THUMB, LOOP_THUMB), interpolation=cv2.INTER_AREA
                )
                thumbs.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
                if li % 5 == 0 or li == nw - 1:
                    self.after(
                        0,
                        lambda li=li, nw=nw, a=win_a, b=win_b: self.status.configure(
                            text=f"Loop-Suche Ausschnitt {a}…{b}: {li + 1}/{nw}"
                        ),
                    )

            T = np.stack([t.astype(np.float32).ravel() for t in thumbs], axis=0)
            peaks: list[tuple[int, int, float, int]] = []  # lokal i,j,mse_sim,length
            last = nw - 1  # lokales Fenster-Ende

            def _add_local_max_ends(i: int, sim: np.ndarray, j0: int) -> None:
                m = len(sim)
                for k in range(m):
                    s = float(sim[k])
                    prev_s = float(sim[k - 1]) if k > 0 else -1.0
                    next_s = float(sim[k + 1]) if k + 1 < m else -1.0
                    if s >= prev_s and s >= next_s:
                        j = j0 + k
                        peaks.append((i, j, s, j - i))

            for i in range(0, nw - min_gap):
                j0 = i + min_gap
                block = T[j0:]
                diff = block - T[i]
                mse = np.mean(diff * diff, axis=1)
                sim = 1.0 / (1.0 + mse)
                _add_local_max_ends(i, sim, j0)
                if i % 10 == 0:
                    self.after(
                        0,
                        lambda i=i, nw=nw: self.status.configure(
                            text=f"Loop-Suche: Paare… {i}/{nw - min_gap}"
                        ),
                    )

            if last >= min_gap:
                i_hi = last - min_gap
                block = T[: i_hi + 1]
                diff = block - T[last]
                mse = np.mean(diff * diff, axis=1)
                sim = 1.0 / (1.0 + mse)
                m = len(sim)
                for k in range(m):
                    s = float(sim[k])
                    prev_s = float(sim[k - 1]) if k > 0 else -1.0
                    next_s = float(sim[k + 1]) if k + 1 < m else -1.0
                    if s >= prev_s and s >= next_s:
                        peaks.append((k, last, s, last - k))

            def _mse_pair(i: int, j: int) -> float:
                d = T[i] - T[j]
                return float(1.0 / (1.0 + np.mean(d * d)))

            must: list[tuple[int, int, float, int]] = []
            if last >= min_gap:
                must.append((0, last, _mse_pair(0, last), last))
            must.extend(
                sorted(
                    [p for p in peaks if p[0] == 0], key=lambda t: t[2], reverse=True
                )[:15]
            )
            must.extend(
                sorted(
                    [p for p in peaks if p[1] == last], key=lambda t: t[2], reverse=True
                )[:15]
            )

            if not peaks and not must:
                self.after(
                    0, lambda: self._find_done_err("Keine Loop-Kandidaten gefunden")
                )
                return

            if peaks:
                best_mse = max(p[2] for p in peaks)
                mse_thresh = max(1e-6, best_mse * 0.90)
                rough = [p for p in peaks if p[2] >= mse_thresh]
                rough.sort(key=lambda t: (t[2], t[3]), reverse=True)
                rough = rough[:100]
            else:
                rough = []
            seen = {(i, j) for i, j, _, _ in rough}
            for p in must:
                if (p[0], p[1]) not in seen:
                    rough.append(p)
                    seen.add((p[0], p[1]))

            self.after(
                0,
                lambda: self.status.configure(
                    text=f"Loop-Suche: SSIM auf {len(rough)} Kandidaten…"
                ),
            )
            refined: list[tuple[int, int, float, int]] = []
            for i, j, _ms, length in rough:
                s = similarity_gray(thumbs[i], thumbs[j])
                refined.append((i, j, s, length))

            if not refined:
                self.after(
                    0, lambda: self._find_done_err("Keine Loop-Kandidaten gefunden")
                )
                return

            full_span_s = next(
                (s for i, j, s, _ in refined if i == 0 and j == last),
                similarity_gray(thumbs[0], thumbs[last]),
            )

            strong = [p for p in refined if p[2] >= LOOP_SSIM_MIN]
            soft = [p for p in refined if p[2] >= LOOP_SSIM_SOFT]
            pool = strong if strong else soft
            weak_only = not strong

            def _sort_key(t: tuple[int, int, float, int]) -> tuple:
                i, j, s, length = t
                full = 1 if (i == 0 and j == last) else 0
                edge = 1 if (i == 0 or j == last) else 0
                return (length, s, full, edge)

            pool.sort(key=_sort_key, reverse=True)

            sep = max(3, int(round(fps * 0.35)))
            chosen_local: list[tuple[int, int, float]] = []
            for i, j, s, _length in pool:
                if any(
                    abs(i - ci) < sep and abs(j - cj) < sep
                    for ci, cj, _ in chosen_local
                ):
                    continue
                chosen_local.append((i, j, s))
                if len(chosen_local) >= LOOP_MAX_CANDS:
                    break

            if (
                full_span_s is not None
                and full_span_s >= (LOOP_SSIM_MIN if strong else LOOP_SSIM_SOFT)
                and not any(i == 0 and j == last for i, j, _ in chosen_local)
            ):
                chosen_local.append((0, last, full_span_s))
                chosen_local.sort(
                    key=lambda t: (
                        t[1] - t[0],
                        t[2],
                        1 if (t[0] == 0 and t[1] == last) else 0,
                    ),
                    reverse=True,
                )
                chosen_local = chosen_local[:LOOP_MAX_CANDS]

            # Lokal → global (Spinbox-Koordinaten)
            chosen = [(win_a + i, win_a + j, s) for i, j, s in chosen_local]
            win_last = win_b

            metric = "SSIM"
            self.after(
                0,
                lambda: self._find_done_multi(
                    chosen, metric, win_a, win_last, full_span_s, weak_only
                ),
            )
        except Exception as e:
            self.after(0, lambda: self._find_done_err(str(e)))

    def _find_done_err(self, info: str) -> None:
        self._busy = False
        self.status.configure(text=f"Loop-Suche fehlgeschlagen: {info}")
        messagebox.showerror("Loop", info)

    def _find_done_multi(
        self,
        cands: list[tuple[int, int, float]],
        metric: str,
        win_a: int,
        win_b: int,
        full_span_s: float | None,
        weak_only: bool,
    ) -> None:
        self._busy = False
        self._loop_cands = cands
        self.lst_cand.delete(0, tk.END)
        fps = self._source_fps()
        for rank, (st, en, sc) in enumerate(cands, 1):
            length = en - st
            dur = length / fps
            tag = ""
            if st == win_a and en == win_b:
                tag = "  [Fenster]"
            elif st == win_a:
                tag = "  [WinStart]"
            elif en == win_b:
                tag = "  [→WinEnde]"
            if sc < LOOP_SSIM_MIN:
                tag += "  (schwach)"
            self.lst_cand.insert(
                tk.END,
                f"{rank:2d}.  {st:5d}→{en:<5d}  len={length:4d}  "
                f"{dur:6.2f}s  {metric}={sc:.4f}{tag}",
            )

        span_txt = (
            f"{win_a}↔{win_b} {metric}={full_span_s:.4f}"
            if full_span_s is not None
            else f"{win_a}↔{win_b} n/a"
        )
        if not cands:
            self.lbl_sim.configure(text=f"Keine Loops – {span_txt}")
            self.status.configure(
                text=f"Keine Kandidaten ≥ {LOOP_SSIM_SOFT:.2f}. {span_txt}"
            )
            messagebox.showinfo(
                "Loop",
                f"Kein brauchbarer Loop im Fenster {win_a}…{win_b}.\n{span_txt}\n"
                f"Mindestens {metric}≥{LOOP_SSIM_MIN:.2f} für starke Loops.",
            )
            return

        self.lst_cand.selection_set(0)
        self.lst_cand.activate(0)
        st, en, sc = cands[0]
        self.loop_start = st
        self.loop_end = en
        self.sp_start.set(st)
        self.sp_end.set(en)
        warn = " — nur schwache Treffer!" if weak_only else ""
        self.lbl_sim.configure(
            text=f"{len(cands)} Loops – Top: {st}→{en} ({metric}={sc:.4f}) | {span_txt}{warn}"
        )
        self.status.configure(
            text=f"{len(cands)} Loops in {win_a}…{win_b} "
            f"(SSIM≥{LOOP_SSIM_MIN if not weak_only else LOOP_SSIM_SOFT:.2f}, "
            f"längste zuerst). {span_txt}."
        )
        self._clear_seam_adjust()
        if weak_only:
            messagebox.showwarning(
                "Loop",
                f"Keine starken Loops im Fenster {win_a}…{win_b} "
                f"(SSIM≥{LOOP_SSIM_MIN:.2f}).\n"
                f"Liste zeigt schwächere Treffer (SSIM≥{LOOP_SSIM_SOFT:.2f}).\n"
                f"{span_txt}",
            )
        self.goto_frame(st)

    def _selected_cand(self) -> tuple[int, int, float] | None:
        sel = self.lst_cand.curselection()
        if not sel or not self._loop_cands:
            return None
        idx = int(sel[0])
        if idx < 0 or idx >= len(self._loop_cands):
            return None
        return self._loop_cands[idx]

    def _on_cand_select(self, _ev=None) -> None:
        c = self._selected_cand()
        if c is None:
            return
        st, _en, _sc = c
        if st != self.frame_idx:
            self.goto_frame(st)

    def _on_cand_activate(self, _ev=None) -> None:
        self._apply_selected_cand()

    def _apply_selected_cand(self) -> None:
        c = self._selected_cand()
        if c is None:
            messagebox.showinfo("Loop", "Bitte einen Kandidaten in der Liste wählen.")
            return
        st, en, sc = c
        self.loop_start = st
        self.loop_end = en
        self.sp_start.set(st)
        self.sp_end.set(en)
        metric = "SSIM"
        self.lbl_sim.configure(
            text=f"Gewählt: {st}→{en}  ({metric}={sc:.4f}, len={en - st})"
        )
        self.status.configure(text=f"Loop gesetzt: {st}→{en}")
        self._clear_seam_adjust()
        self.goto_frame(st)

    # -------------------------------------------------------------- export
    def export_mp4(self) -> None:
        if not self._has_source():
            return
        if self._busy:
            return
        self._stop_play()
        self._stop_xfade()
        self._sync_loop_vars()
        start = int(self.sp_start.get())
        end = int(self.sp_end.get())
        if end < start:
            messagebox.showwarning("Export", "Loop-Ende muss ≥ Start sein.")
            return
        if end == start and self.n_frames > 1:
            messagebox.showwarning(
                "Export",
                "Loop-Ende muss größer als Start sein "
                "(außer bei einem einzelnen Standbild).",
            )
            return
        try:
            fps = float(self.var_fps.get().replace(",", "."))
        except ValueError:
            messagebox.showwarning("Export", "FPS ungültig.")
            return
        if fps <= 0:
            messagebox.showwarning("Export", "FPS muss > 0 sein.")
            return
        out = filedialog.asksaveasfilename(
            title="MP4 speichern",
            defaultextension=".mp4",
            initialfile="dial.mp4",
            filetypes=[("MP4", "*.mp4"), ("Alle", "*.*")],
        )
        if not out:
            return
        if not self._sync_crop_from_fields():
            return
        use_seam = (
            bool(self.var_seam_export.get())
            and self._seam_adjust is not None
            and end > start
        )
        self._busy = True
        self.status.configure(text="Exportiere…")
        threading.Thread(
            target=self._export_worker,
            args=(Path(out), start, end, fps, use_seam),
            daemon=True,
        ).start()

    def _export_indices(self, start: int, end: int, fps: float) -> list[int]:
        """Frame indices to write. Still (start==end) → hold STILL_HOLD_S."""
        if end > start:
            return list(range(start, end + 1))
        n = max(2, int(round(float(fps) * STILL_HOLD_S)))
        return [start] * n

    def _open_writer(self, out_path: Path, fps: float) -> cv2.VideoWriter | None:
        # Video-only (OpenCV schreibt keine Tonspur).
        for tag in ("mp4v", "avc1", "H264", "XVID"):
            fourcc = cv2.VideoWriter_fourcc(*tag)
            writer = cv2.VideoWriter(
                str(out_path), fourcc, fps, (OUT_SIZE, OUT_SIZE)
            )
            if writer.isOpened():
                return writer
            writer.release()
        return None

    def _export_worker(
        self,
        out_path: Path,
        start: int,
        end: int,
        fps: float,
        use_seam: bool,
    ) -> None:
        try:
            if shutil.which("ffmpeg"):
                frames_written, how = self._export_ffmpeg(
                    out_path, start, end, fps, use_seam
                )
            else:
                frames_written, how = self._export_opencv(
                    out_path, start, end, fps, use_seam
                )

            if frames_written == 0:
                self.after(
                    0, lambda: self._export_done(False, "Keine Frames geschrieben.")
                )
                return

            size_kb = out_path.stat().st_size / 1024.0
            dur = frames_written / fps if fps > 0 else 0
            seam = self._seam_adjust if use_seam else None
            seam_txt = "nein"
            if seam:
                seam_txt = (
                    f"ja (SSIM {seam['ssim']:.3f}, "
                    f"Ramp {min(SEAM_RAMP_FRAMES, end - start)} Fr.)"
                )
            msg = (
                f"{frames_written} Frames → {out_path.name}\n"
                f"Auflösung: {OUT_SIZE}×{OUT_SIZE} (Pi-Dial)\n"
                f"Größe: {size_kb:.1f} KB\n"
                f"Loop ~{dur:.2f} s @ {fps:.1f} fps\n"
                f"Naht-Anpassung: {seam_txt}\n"
                f"Audio: nein (abgeschnitten)\n"
                f"Encoder: {how}\n"
                f"Ausrichtung: aufrecht (Portrait-Panel)\n"
                f"→ auf dem Pi z. B. nach assets/vid/ legen"
            )
            self.after(0, lambda: self._export_done(True, msg))
        except Exception as e:
            self.after(0, lambda: self._export_done(False, str(e)))

    def _export_ffmpeg(
        self,
        out_path: Path,
        start: int,
        end: int,
        fps: float,
        use_seam: bool,
    ) -> tuple[int, str]:
        """H.264 MP4 via ffmpeg pipe, explicitly -an (no audio)."""
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{OUT_SIZE}x{OUT_SIZE}",
            "-r",
            f"{fps:.6f}".rstrip("0").rstrip("."),
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None
        frames_written = 0
        start_crop = None
        indices = self._export_indices(start, end, fps)
        if use_seam and self._seam_adjust is not None and end > start:
            fs = self._read_frame(start)
            if fs is not None:
                start_crop = self.extract_crop(fs)
        try:
            for i in indices:
                fr = self._read_frame(i)
                if fr is None:
                    continue
                crop = self._export_loop_crop(
                    i, start, end, start_crop, fr, use_seam and end > start
                )
                if not crop.flags["C_CONTIGUOUS"]:
                    crop = np.ascontiguousarray(crop)
                proc.stdin.write(crop.tobytes())
                frames_written += 1
                if frames_written % 5 == 0:
                    self.after(
                        0,
                        lambda n=frames_written: self.status.configure(
                            text=f"Exportiere… {n} Frames"
                        ),
                    )
            proc.stdin.close()
            err = proc.stderr.read() if proc.stderr else b""
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(
                    f"ffmpeg exit {rc}: {err.decode(errors='replace')[-800:]}"
                )
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
            raise
        return frames_written, "ffmpeg libx264 (-an)"

    def _export_opencv(
        self,
        out_path: Path,
        start: int,
        end: int,
        fps: float,
        use_seam: bool,
    ) -> tuple[int, str]:
        """Fallback: OpenCV VideoWriter (always video-only, no audio track)."""
        writer = self._open_writer(out_path, fps)
        if writer is None:
            raise RuntimeError(
                "Kein ffmpeg und kein VideoWriter-Codec (mp4v/avc1/H264)."
            )
        frames_written = 0
        start_crop = None
        indices = self._export_indices(start, end, fps)
        if use_seam and self._seam_adjust is not None and end > start:
            fs = self._read_frame(start)
            if fs is not None:
                start_crop = self.extract_crop(fs)
        try:
            for i in indices:
                fr = self._read_frame(i)
                if fr is None:
                    continue
                crop = self._export_loop_crop(
                    i, start, end, start_crop, fr, use_seam and end > start
                )
                writer.write(crop)
                frames_written += 1
                if frames_written % 5 == 0:
                    self.after(
                        0,
                        lambda n=frames_written: self.status.configure(
                            text=f"Exportiere… {n} Frames"
                        ),
                    )
        finally:
            writer.release()
        return frames_written, "OpenCV (video-only)"

    def _export_done(self, ok: bool, msg: str) -> None:
        self._busy = False
        self.status.configure(
            text="Export fertig." if ok else f"Export fehlgeschlagen: {msg}"
        )
        if ok:
            messagebox.showinfo("Export", msg)
        else:
            messagebox.showerror("Export", msg)

    def _on_close(self) -> None:
        self._stop_play()
        self._release_source()
        self.destroy()


def main() -> None:
    app = VideoToolPi()
    app.mainloop()


if __name__ == "__main__":
    main()
