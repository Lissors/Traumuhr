#!/usr/bin/env python3
"""Deploy audio.py, prewarm 48k WAV cache, raise PipeWire quantum."""
from __future__ import annotations
import os

import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE = "/home/li/Traumuhr_Raspberry"

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def run(c: paramiko.SSHClient, cmd: str, timeout: int = 120) -> str:
    print(">>>", cmd[:140].replace("\n", " "))
    _, o, e = c.exec_command(cmd, timeout=timeout)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    if out:
        print(out.rstrip())
    if err.strip():
        print(err[:1000].rstrip())
    return out


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

    sftp = c.open_sftp()
    sftp.put(str(ROOT / "traumuhr" / "audio.py"), f"{REMOTE}/traumuhr/audio.py")
    sftp.close()

    # Persistent higher quantum for HDMI chimes
    run(
        c,
        "mkdir -p ~/.config/pipewire/pipewire.conf.d && "
        "cat > ~/.config/pipewire/pipewire.conf.d/10-traum-quantum.conf <<'EOF'\n"
        "context.properties = {\n"
        "  default.clock.rate          = 48000\n"
        "  default.clock.allowed-rates = [ 48000 ]\n"
        "  default.clock.quantum       = 2048\n"
        "  default.clock.min-quantum   = 1024\n"
        "  default.clock.max-quantum   = 8192\n"
        "}\n"
        "EOF",
    )

    # Prewarm cache for all clock (+ short alarm) mp3s
    run(
        c,
        r"""
export XDG_RUNTIME_DIR=/run/user/1000
CACHE=/home/li/Traumuhr_Raspberry/assets/sounds/.cache48
mkdir -p "$CACHE"
find /home/li/Traumuhr_Raspberry/assets/sounds/clock -name '*.mp3' -print0 | while IFS= read -r -d '' f; do
  rel=${f#/home/li/Traumuhr_Raspberry/assets/sounds/}
  key=${rel//\//__}.wav
  out="$CACHE/$key"
  echo "resample $rel"
  ffmpeg -y -hide_banner -loglevel error -i "$f" \
    -af aresample=resampler=soxr:precision=28 -ar 48000 -ac 2 -c:a pcm_s16le "$out"
done
ls -la "$CACHE"
systemctl --user restart pipewire wireplumber pipewire-pulse
sleep 1.5
systemctl --user restart traumuhr.service
sleep 1.5
pw-metadata -n settings 0 2>/dev/null | grep -E 'clock\.(rate|quantum)' || true
wpctl status | sed -n '/Audio/,/Video/p'
systemctl --user is-active traumuhr.service
""",
        timeout=180,
    )
    c.close()
    print("DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
