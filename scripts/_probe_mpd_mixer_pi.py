#!/usr/bin/env python3
from __future__ import annotations
import os

import sys
import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
cmd = r"""
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
export PULSE_SERVER=unix:/run/user/1000/pulse/native
echo '=== mpd.conf outputs ==='
grep -A20 'audio_output' /etc/mpd.conf 2>/dev/null || grep -A20 'audio_output' /home/li/Traumuhr_Raspberry/multimedia/mpd.conf
echo '=== mpc volume / outputs ==='
mpc volume; mpc outputs
echo '=== pulse ==='
pactl get-sink-volume @DEFAULT_SINK@
echo '=== change mpc volume to 40 then 90, watch pulse ==='
mpc volume 40; sleep 0.3; echo -n 'mpc40 '; mpc volume; pactl get-sink-volume @DEFAULT_SINK@
mpc volume 90; sleep 0.3; echo -n 'mpc90 '; mpc volume; pactl get-sink-volume @DEFAULT_SINK@
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
