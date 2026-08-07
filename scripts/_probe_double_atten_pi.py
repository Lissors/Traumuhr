#!/usr/bin/env python3
"""Probe whether MPD softvol + Pulse both attenuate (double attenuation)."""
from __future__ import annotations
import os

import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)


def run(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(out)
    print()
    return out


remote = r"""
set -euo pipefail
export XDG_RUNTIME_DIR=/run/user/1000
export PULSE_SERVER=unix:/run/user/1000/pulse/native
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus

echo '=== MPD conf audio_output / mixer ==='
for f in /etc/mpd.conf /home/li/Traumuhr_Raspberry/multimedia/mpd.conf; do
  if [[ -f "$f" ]]; then
    echo "--- $f ---"
    grep -nE 'mixer|softvol|audio_output|replaygain|volume|type|name|device' "$f" | head -60 || true
  fi
done

echo '=== mpd process / conf path ==='
ps -o args= -C mpd 2>/dev/null | head -3 || true
systemctl status mpd --no-pager 2>/dev/null | head -15 || true

echo '=== current volumes ==='
mpc volume || true
mpc outputs || true
pactl get-sink-volume @DEFAULT_SINK@ | head -2 || true
pactl get-default-sink || true
pactl list short sinks || true

echo '=== apply script on Pi ==='
cat /usr/local/bin/traum-volume-apply.sh 2>/dev/null || echo 'missing apply'
systemctl --user is-active traum-volume-sync.service 2>/dev/null || true

echo '=== test: set mpc 40, read pulse (sync may remap) ==='
mpc volume 40
sleep 0.5
echo -n 'mpc='; mpc volume
echo -n 'pulse='; pactl get-sink-volume @DEFAULT_SINK@ | head -1

echo '=== test: set mpc 100, pulse should follow apply ==='
mpc volume 100
sleep 0.5
echo -n 'mpc='; mpc volume
echo -n 'pulse='; pactl get-sink-volume @DEFAULT_SINK@ | head -1

echo '=== librespot flags ==='
pgrep -n librespot >/dev/null && tr '\0' '\n' < /proc/$(pgrep -n librespot)/cmdline | grep -E 'volume|mixer|backend' || echo 'no librespot'

echo '=== sink inputs (who is playing into pulse) ==='
pactl list sink-inputs 2>/dev/null | grep -E 'Sink Input|Volume:|application.name|media.name|Mute:' | head -40 || true

echo DONE
"""

_, o, e = c.exec_command(remote, timeout=45)
out = (o.read() + e.read()).decode("utf-8", "replace")
print(out)
c.close()
