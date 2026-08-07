"""MP3 playback via pygame.mixer.music with a simple sequential queue."""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import pygame

from . import config

# Pre-resampled WAV cache (48 kHz stereo) — avoids wobbly SDL resample of 22.05 kHz mono.
_CACHE_DIR = config.VID_DIR.parent / "sounds" / ".cache48"
# SDL_mixer music/Sound volume is integer 0..128 → gains below ~1/128 mute.
_SDL_VOL_MIN = 1.0 / 128.0


def _pipewire_default_sink() -> tuple[str, bool]:
    """Return (description, is_real). Dummy/null sinks are not audible."""
    try:
        out = subprocess.check_output(
            ["wpctl", "status"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return ("unbekannt", True)
    in_audio = False
    for raw in out.splitlines():
        # strip tree glyphs: "│  *   56. Internes Audio …"
        s = raw.replace("│", " ").replace("├", " ").replace("└", " ").strip()
        if s.startswith("Audio"):
            in_audio = True
            continue
        if in_audio and s.startswith("Video"):
            break
        if in_audio and "*" in s:
            # "*   56. Internes Audio Digital Stereo (HDMI) [vol: 0.80]"
            star = s.split("*", 1)[1].strip()
            parts = star.split(".", 1)
            desc = parts[1].strip() if len(parts) > 1 else star
            desc = desc.split("[", 1)[0].strip()
            low = desc.lower()
            real = not (
                "dummy" in low
                or "null" in low
                or "auto_null" in low
                or desc == ""
            )
            return (desc or "unbekannt", real)
    return ("kein Sink", False)


def _probe_audio(path: Path) -> tuple[int, int] | None:
    """Return (sample_rate, channels) or None if unknown."""
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=sample_rate,channels",
                "-of",
                "csv=p=0",
                str(path),
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None
    parts = [p.strip() for p in out.split(",") if p.strip()]
    if len(parts) < 2:
        return None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None


def _cache_key(src: Path) -> str:
    try:
        sounds_root = config.VID_DIR.parent / "sounds"
        rel = src.resolve().relative_to(sounds_root.resolve())
        return str(rel).replace("\\", "__").replace("/", "__")
    except ValueError:
        return src.name


def _materialize_48k_mp3(src: Path) -> Path:
    """Long alarms: 48 kHz stereo MP3 (avoids 100MB+ PCM OOM on Pi)."""
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return src
    out = _CACHE_DIR / f"{_cache_key(src)}.mp3"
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
        "-ar",
        "48000",
        "-ac",
        "2",
        "-codec:a",
        "libmp3lame",
        "-q:a",
        "4",
        str(out),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=180)
        if out.is_file() and out.stat().st_size > 0:
            print(
                f"Audio: play-mp3 {src.name} -> {out.stat().st_size} B",
                flush=True,
            )
            return out
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Audio: play-mp3 fehlgeschlagen ({src.name}): {e}", flush=True)
        try:
            if out.is_file():
                out.unlink()
        except OSError:
            pass
    return src


def _materialize_48k(path: Path) -> Path:
    """Playable path for pygame: small files → 48k PCM; large → 48k MP3."""
    src = Path(path)
    try:
        size = src.stat().st_size
    except OSError:
        return src

    # Long wake tones: never expand to PCM (OOM risk on 2GB Pi)
    if size >= 4_000_000:
        return _materialize_48k_mp3(src)

    probe = _probe_audio(src)
    if probe is not None:
        rate, ch = probe
        if rate == 48000 and ch >= 2:
            return src

    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return src
    out = _CACHE_DIR / f"{_cache_key(src)}.wav"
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
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(out),
    ]
    # Prefer Soxr when ffmpeg was built with it (cleaner upsample from 22.05 kHz).
    cmd_soxr = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-af",
        "aresample=resampler=soxr:precision=28",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(out),
    ]
    try:
        try:
            subprocess.run(cmd_soxr, check=True, timeout=60)
        except subprocess.CalledProcessError:
            subprocess.run(cmd, check=True, timeout=60)
        return out if out.is_file() else src
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Audio: resample fehlgeschlagen ({src.name}): {e}", flush=True)
        return src


def _gain_bucket(gain: float) -> int:
    """Quantize gain for cache keys (0.0001 steps) — avoids unbounded files."""
    return max(0, int(round(float(gain) * 10000.0)))


def _materialize_gain(path: Path, gain: float) -> Path | None:
    """Full-scale 48k path with linear gain baked in (music path, vol=1.0)."""
    g = float(gain)
    if g <= 0.0:
        return None
    base = _materialize_48k(path)
    q = _gain_bucket(g)
    if q <= 0:
        return None
    if q >= 10000:
        return base
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return base
    suffix = base.suffix.lower() if base.suffix else ".wav"
    if suffix not in (".wav", ".mp3"):
        suffix = ".wav"
    out = _CACHE_DIR / f"{_cache_key(Path(path))}__vg{q}{suffix}"
    try:
        if out.is_file() and out.stat().st_mtime >= base.stat().st_mtime:
            return out
    except OSError:
        pass
    vol = q / 10000.0
    if suffix == ".mp3":
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(base),
            "-af",
            f"volume={vol}",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-codec:a",
            "libmp3lame",
            "-q:a",
            "4",
            str(out),
        ]
    else:
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(base),
            "-af",
            f"volume={vol}",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out),
        ]
    try:
        subprocess.run(cmd, check=True, timeout=180)
        if out.is_file() and out.stat().st_size > 0:
            return out
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Audio: gain-bake fehlgeschlagen ({path.name}): {e}", flush=True)
        try:
            if out.is_file():
                out.unlink()
        except OSError:
            pass
    return base


def _try_scaled_sound(path: Path, gain: float) -> pygame.mixer.Sound | None:
    """Load short WAV as Sound and sample-scale (beats SDL 1/128 mute)."""
    if gain <= 0.0:
        return None
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size >= 4_000_000 or path.suffix.lower() not in (".wav", ".ogg"):
        return None
    try:
        raw = pygame.mixer.Sound(str(path))
    except pygame.error:
        return None
    from . import alarm_cfg

    scaled = alarm_cfg.make_scaled_sound(raw, gain)
    if scaled is None:
        # Fallback: mixer volume only (may mute below 1/128)
        raw.set_volume(min(1.0, max(float(gain), _SDL_VOL_MIN)))
        return raw
    scaled.set_volume(1.0)
    return scaled  # type: ignore[return-value]


class Player:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._queue: list[Path] = []
        self._volume = 0.1
        self._playing = False
        self._inited = False
        self._last_warn = ""
        self._loop = False
        self._loop_paths: list[Path] = []
        self._sound_channel: pygame.mixer.Channel | None = None
        self._current_src: Path | None = None
        self._use_sound = False

    @property
    def ready(self) -> bool:
        return bool(self._inited)

    def init(self) -> None:
        if self._inited:
            return
        try:
            if pygame.mixer.get_init() is None:
                # Match HDMI / PipeWire clock; larger buffer = fewer xruns.
                pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=4096)
        except pygame.error as e:
            print(f"Audio: mixer init fehlgeschlagen: {e}", flush=True)
            return
        self._inited = True
        try:
            from . import tick as tick_mod

            tick_mod.invalidate()
        except Exception:
            pass
        sink, real = _pipewire_default_sink()
        if not real:
            msg = (
                f"Audio: kein hörbares Gerät (Sink={sink}). "
                "HDMI-Panel meldet kein Audio (ELD leer) → Ton geht ins Leere. "
                "USB-Lautsprecher/Soundkarte oder Bluetooth nötig."
            )
            print(msg, flush=True)
            self._last_warn = msg
        else:
            print(f"Audio: Sink={sink}", flush=True)
            self._last_warn = ""

    def status(self) -> dict:
        sink, real = _pipewire_default_sink()
        warn = ""
        if not real:
            warn = (
                f"Kein hörbares Audio-Gerät (aktuell: {sink}). "
                "Das HDMI-Display meldet kein Audio (ELD leer) — "
                "USB-Lautsprecher/Soundkarte oder Bluetooth anschließen."
            )
        return {
            "busy": self.busy,
            "sink": sink,
            "ok": bool(real and self._inited),
            "warn": warn,
        }

    @property
    def busy(self) -> bool:
        with self._lock:
            if self._loop:
                return True
            if self._queue:
                return True
            if not self._inited:
                return False
            if self._use_sound and self._sound_channel is not None:
                try:
                    return bool(self._sound_channel.get_busy())
                except pygame.error:
                    return False
            try:
                return bool(pygame.mixer.music.get_busy())
            except pygame.error:
                return False

    def set_volume(self, vol: float) -> None:
        v = max(0.0, min(1.0, float(vol)))
        with self._lock:
            old = self._volume
            self._volume = v
            playing = self._playing
            use_sound = self._use_sound
            src = self._current_src
            looping = self._loop
            q = list(self._queue)
            loop_paths = list(self._loop_paths)
        if not playing or src is None:
            return
        # Sample-scaled playback: restart current track at new gain (slider ~1 Hz).
        if abs(v - old) < 1e-9:
            return
        with self._lock:
            self._queue = [src] + q
            self._loop = looping
            self._loop_paths = loop_paths
            self._playing = False
            try:
                if use_sound and self._sound_channel is not None:
                    self._sound_channel.stop()
                else:
                    pygame.mixer.music.stop()
            except pygame.error:
                pass
        self._start_next()

    def stop(self) -> None:
        with self._lock:
            self._queue.clear()
            self._loop = False
            self._loop_paths = []
            self._playing = False
            self._current_src = None
            self._use_sound = False
            if self._inited:
                try:
                    if self._sound_channel is not None:
                        self._sound_channel.stop()
                except pygame.error:
                    pass
                try:
                    pygame.mixer.music.stop()
                except pygame.error:
                    pass

    def release_device(self) -> None:
        """Stop playback and quit mixer so HDMI audio link can drop cleanly."""
        self.stop()
        with self._lock:
            if not self._inited:
                return
            try:
                pygame.mixer.quit()
            except pygame.error:
                pass
            self._inited = False
            self._sound_channel = None
        try:
            from . import tick as tick_mod

            tick_mod.invalidate()
        except Exception:
            pass

    def play_queue(
        self,
        paths: list[Path],
        volume: float | None = None,
        *,
        loop: bool = False,
    ) -> None:
        """Replace queue and start first file. Missing paths are skipped."""
        clean = [Path(p) for p in paths if p and Path(p).is_file()]
        if not clean:
            print("Audio: keine abspielbare Datei in Queue", flush=True)
            return
        self.init()
        if not self._inited:
            return
        sink, real = _pipewire_default_sink()
        if not real:
            print(
                f"Audio: spiele {len(clean)} Datei(en), aber Sink={sink} "
                "(nicht hörbar)",
                flush=True,
            )
        with self._lock:
            if volume is not None:
                self._volume = max(0.0, min(1.0, float(volume)))
            self._queue = list(clean)
            self._loop = bool(loop)
            self._loop_paths = list(clean) if loop else []
            self._playing = False
            self._current_src = None
            try:
                if self._sound_channel is not None:
                    self._sound_channel.stop()
                pygame.mixer.music.stop()
            except pygame.error:
                pass
        self._start_next()

    def _start_next(self) -> None:
        with self._lock:
            if not self._queue:
                if self._loop and self._loop_paths:
                    self._queue = list(self._loop_paths)
                else:
                    self._playing = False
                    self._current_src = None
                    self._use_sound = False
                    return
            path = self._queue.pop(0)
            vol = self._volume
        if vol <= 0.0:
            self._start_next()
            return
        play_path = _materialize_48k(path)
        # Prefer in-memory sample scale for short WAV (chimes / short alarms).
        snd = _try_scaled_sound(play_path, vol)
        if snd is not None:
            try:
                try:
                    pygame.mixer.music.stop()
                except pygame.error:
                    pass
                with self._lock:
                    if self._sound_channel is None:
                        self._sound_channel = pygame.mixer.Channel(0)
                    ch = self._sound_channel
                    loops = (
                        -1
                        if (
                            self._loop
                            and not self._queue
                            and len(self._loop_paths) == 1
                        )
                        else 0
                    )
                    self._use_sound = True
                    self._current_src = path
                    self._playing = True
                ch.play(snd, loops=loops)
                print(f"Audio: play {path.name} (sample-gain={vol:.5f})", flush=True)
                return
            except pygame.error as e:
                print(f"Audio: Sound-play fehlgeschlagen {path}: {e}", flush=True)

        # Long / non-WAV: bake gain into file, music volume = 1.0
        gained = _materialize_gain(path, vol)
        if gained is None:
            self._start_next()
            return
        try:
            with self._lock:
                ch = self._sound_channel
            if ch is not None:
                try:
                    ch.stop()
                except pygame.error:
                    pass
            pygame.mixer.music.set_volume(1.0)
            pygame.mixer.music.load(str(gained))
            with self._lock:
                loops = (
                    -1
                    if (
                        self._loop
                        and not self._queue
                        and len(self._loop_paths) == 1
                    )
                    else 0
                )
                self._use_sound = False
                self._current_src = path
                self._playing = True
            pygame.mixer.music.play(loops=loops)
            print(f"Audio: play {path.name} (baked-gain={vol:.5f})", flush=True)
        except pygame.error as e:
            print(f"Audio: play fehlgeschlagen {path}: {e}", flush=True)
            with self._lock:
                self._playing = False
                self._current_src = None
            self._start_next()

    def pump(self) -> None:
        """Advance queue when current track ends. Call each frame."""
        if not self._inited:
            return
        with self._lock:
            playing = self._playing
            queued = bool(self._queue)
            looping = self._loop
            use_sound = self._use_sound
            ch = self._sound_channel
        if not playing and not queued and not looping:
            return
        try:
            if use_sound and ch is not None:
                busy = bool(ch.get_busy())
            else:
                busy = bool(pygame.mixer.music.get_busy())
        except pygame.error:
            busy = False
        if playing and not busy:
            with self._lock:
                self._playing = False
            self._start_next()


# Process-wide singleton used by app + web command bridge
player = Player()
