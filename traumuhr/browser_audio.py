"""Compact audio for browser sound tests (VPN-friendly MP3)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import config

_CACHE = config.VID_DIR.parent / "sounds" / ".cache_browser"


def materialize_browser_mp3(path: Path) -> Path:
    """Return a reasonably small MP3 for HTMLAudioElement over VPN.

    Pi playback stays on the original file; only the browser download is compressed.
    """
    src = Path(path)
    if not src.is_file():
        return src
    # Already a modest MP3 — serve as-is
    try:
        if src.suffix.lower() == ".mp3" and src.stat().st_size <= 6_000_000:
            return src
    except OSError:
        return src

    try:
        _CACHE.mkdir(parents=True, exist_ok=True)
    except OSError:
        return src

    try:
        sounds_root = config.VID_DIR.parent / "sounds"
        rel = src.resolve().relative_to(sounds_root.resolve())
        key = str(rel).replace("\\", "__").replace("/", "__")
    except ValueError:
        key = src.name
    out = _CACHE / f"{key}.mp3"
    try:
        if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
            return out
    except OSError:
        pass

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-codec:a",
        "libmp3lame",
        "-q:a",
        "6",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(out),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=180)
        if out.is_file() and out.stat().st_size > 0:
            print(f"Audio: browser-mp3 {src.name} -> {out.stat().st_size} B", flush=True)
            return out
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Audio: browser-mp3 fehlgeschlagen {src.name}: {e}", flush=True)
        try:
            if out.is_file():
                out.unlink()
        except OSError:
            pass
    return src
