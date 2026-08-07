#!/usr/bin/env python3
"""Diagnose MPD/ALSA audio on Traumuhr Pi."""
from __future__ import annotations

import base64
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    script = r"""
set -e
echo '=== mpc ==='
export MPD_HOST=127.0.0.1 MPD_PORT=6600
mpc status || true
mpc outputs || true
mpc volume || true
echo
echo '=== mpd processes / units ==='
systemctl --user is-active traumuhr-mpd 2>/dev/null || true
systemctl is-active mpd 2>/dev/null || true
ps aux | grep -E '[m]pd|[r]aspotify|[l]ibrespot' || true
echo
echo '=== mpd.conf audio ==='
grep -nE 'audio_output|type|name|device|mixer|format' /home/li/Traumuhr_Raspberry/multimedia/mpd.conf 2>/dev/null || true
ls -la /home/li/.config/mpd/ 2>/dev/null || true
echo
echo '=== ALSA cards / aplay ==='
cat /proc/asound/cards || true
aplay -l 2>/dev/null || true
echo
echo '=== amixer (default) ==='
amixer sget Master 2>/dev/null || true
amixer sget PCM 2>/dev/null || true
amixer sget Speaker 2>/dev/null || true
amixer sget Headphone 2>/dev/null || true
echo
echo '=== amixer -c 0 / 1 / 2 ==='
for c in 0 1 2; do
  echo "-- card $c --"
  amixer -c $c scontents 2>/dev/null | head -80 || true
done
echo
echo '=== pactl / pipewire ==='
pactl info 2>/dev/null | head -20 || echo 'no pulse'
wpctl status 2>/dev/null | head -40 || echo 'no wpctl'
echo
echo '=== recent mpd log ==='
journalctl --user -u traumuhr-mpd -n 30 --no-pager 2>/dev/null || true
journalctl -u mpd -n 20 --no-pager 2>/dev/null || true
"""
    b64 = base64.b64encode(script.encode()).decode()
    # no sudo needed for most; use login shell for user mpd
    _, o, e = c.exec_command(
        f"bash -lc 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    err = e.read().decode("utf-8", "replace")
    if err.strip():
        print("STDERR", err, flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
