#!/usr/bin/env python3
"""Inspect sinks / BT and nudge audio so MPD is audible."""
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
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export MPD_HOST=127.0.0.1 MPD_PORT=6600

echo '=== sinks ==='
wpctl status
echo
pactl list sinks short || true
pactl list sink-inputs short || true
echo
echo '=== bluetooth ==='
bluetoothctl devices 2>/dev/null || true
bluetoothctl info 2>/dev/null | head -40 || true
systemctl --user is-active pipewire wireplumber 2>/dev/null || true
echo
echo '=== mpd log /tmp ==='
tail -40 /tmp/mpd-traumuhr.log 2>/dev/null || true
echo
echo '=== disable ALSA fallback (avoid double-open), keep PipeWire ==='
mpc disable 2 || true
mpc enable 1 || true
mpc outputs
echo
echo '=== unmute + volume ==='
wpctl set-mute @DEFAULT_AUDIO_SINK@ 0 || true
wpctl set-volume @DEFAULT_AUDIO_SINK@ 1.0 || true
mpc volume 90
# try both HDMI cards as default if present
for sink in $(pactl list short sinks | awk '{print $2}'); do
  echo "SINK $sink"
done
echo
echo '=== current default ==='
pactl get-default-sink || true
wpctl get-volume @DEFAULT_AUDIO_SINK@ || true
echo
echo '=== speaker-test 1s (may fail headless) ==='
timeout 2 speaker-test -t sine -f 440 -c 2 2>&1 | tail -20 || true
echo
mpc status
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"bash -lc 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
