#!/usr/bin/env python3
from __future__ import annotations
import os

import base64
import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE = r"""
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
export PULSE_SERVER=unix:/run/user/1000/pulse/native

echo '=== traum-raspotify.sh ==='
cat /usr/local/bin/traum-raspotify.sh
echo '=== process cmdline ==='
tr '\0' ' ' < /proc/$(pgrep -n librespot)/cmdline; echo
echo '=== pulse sinks ==='
pactl list sinks short
pactl get-sink-volume @DEFAULT_SINK@
pactl get-sink-mute @DEFAULT_SINK@
echo '=== sink inputs (librespot?) ==='
pactl list sink-inputs 2>/dev/null | grep -E 'Sink Input|Volume|application.name|media.name|Mute' | head -40
echo '=== pipewire/alsa cards ==='
pactl list sinks 2>/dev/null | grep -E 'Name:|Description:|Volume:|Mute:|base volume|device.product' | head -40
echo '=== recent volume events ==='
journalctl --user -u raspotify -n 80 --no-pager 2>/dev/null | grep -iE 'volume|Volume|softvol|mixer|mapped' | tail -30 || true
# also from system journal for user unit
journalctl -n 100 --no-pager 2>/dev/null | grep -iE 'traum-raspotify|VolumeChanged|volume mapped|softvol' | tail -20 || true
echo '=== amixer ==='
amixer sget Master 2>/dev/null | head -10 || true
amixer sget PCM 2>/dev/null | head -10 || true
amixer sget Speaker 2>/dev/null | head -10 || true
amixer sget Headphone 2>/dev/null | head -10 || true
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
_, stdout, stderr = c.exec_command(
    f"echo {b64} | base64 -d | bash",
    timeout=40,
)
print(stdout.read().decode("utf-8", "replace"))
err = stderr.read().decode("utf-8", "replace")
if err.strip():
    print("STDERR:", err)
c.close()
