# Traumuhr video tool

PC utility: crop a video, GIF, or still image, find a loop, and export a **600×600 MP4** (no audio) for the Traumuhr dial.

German: [README.md](README.md)

## Requirements

- Python 3.10+
- Optional: [ffmpeg](https://ffmpeg.org/) on PATH (preferred encoder; otherwise OpenCV fallback)
- Dependencies from this folder:

```bash
cd tools/videotool
python -m venv .venv
```

Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux/macOS:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

## Launch

From the repo root:

```bash
python tools/videotool/videotool_pi.py
```

Or with the venv activated from `tools/videotool`:

```bash
python videotool_pi.py
```

## Quick usage

1. Open media (video / GIF / image), set the yellow crop  
2. Optional: search for a loop, adjust the end→start seam  
3. **Export MP4** → place the file in `assets/vid/` (e.g. `dial80.mp4`)  
4. Sync to the Pi: `python scripts/sync_vid_pi.py` (see `assets/vid/README.md`)

Still images: one frame, set crop, export — written as a short held MP4 (~2 s at export FPS).

## Output format

| | |
|---|---|
| Resolution | 600 × 600 |
| Audio | no audio track |
| Codec | H.264 (`yuv420p`), preferably via ffmpeg |
| Orientation | upright (portrait panel) |

Further specs and themes: [assets/vid/README.md](../../assets/vid/README.md).