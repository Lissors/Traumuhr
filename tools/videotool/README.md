# Traumuhr Videotool

PC-Werkzeug: Video, GIF oder Standbild zuschneiden, Loop finden und als **600×600 MP4** (ohne Ton) für das Traumuhr-Zifferblatt exportieren.

Englisch: [README_EN.md](README_EN.md)

## Voraussetzungen

- Python 3.10+
- Optional: [ffmpeg](https://ffmpeg.org/) im PATH (bevorzugter Encoder; sonst OpenCV-Fallback)
- Abhängigkeiten aus diesem Ordner:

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

## Start

Vom Repo-Root:

```bash
python tools/videotool/videotool_pi.py
```

Oder mit aktiviertem venv aus `tools/videotool`:

```bash
python videotool_pi.py
```

## Bedienung (Kurz)

1. Medium öffnen (Video / GIF / Bild), gelben Ausschnitt setzen  
2. Optional: Loop suchen, Naht Ende→Start anpassen  
3. **MP4 exportieren** → Datei nach `assets/vid/` legen (Dateiname z. B. `dial80.mp4`)  
4. Auf den Pi synchronisieren: `python scripts/sync_vid_pi.py` (siehe `assets/vid/README.md`)

Standbilder: ein Frame, Ausschnitt setzen, exportieren – wird als kurze gehaltene MP4 (~2 s bei Export-FPS) geschrieben.

## Ausgabeformat

| | |
|---|---|
| Auflösung | 600 × 600 |
| Audio | keine Tonspur |
| Codec | H.264 (`yuv420p`), bevorzugt via ffmpeg |
| Ausrichtung | aufrecht (Portrait-Panel) |

Weitere Vorgaben und Themes: [assets/vid/README.md](../../assets/vid/README.md).