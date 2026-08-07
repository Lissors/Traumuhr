#!/usr/bin/env python3
"""Verify Spotify volume-ctrl log + MPD/Pulse path after deploy."""
from __future__ import annotations
import os

import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)


def run(cmd: str) -> str:
    _, o, e = c.exec_command(cmd, timeout=30)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(out)
    return out


print("=== cmdline / services")
run(
    "bash -lc '"
    "tr \"\\0\" \" \" < /proc/$(pgrep -n librespot)/cmdline; echo; "
    "systemctl --user is-active raspotify.service traum-volume-sync.service; "
    "journalctl --user -u raspotify.service -n 30 --no-pager 2>/dev/null | "
    "grep -iE \"volume|Mixing|softvol\" | tail -8 || true'"
)

print("=== radio/USB path: mpc 55 → pulse 110%")
run(
    "bash -lc '"
    "export XDG_RUNTIME_DIR=/run/user/1000 PULSE_SERVER=unix:/run/user/1000/pulse/native; "
    "mpc --quiet volume 55; sleep 0.6; "
    "echo -n mpc=; mpc volume; "
    "echo -n sink=; pactl get-sink-volume @DEFAULT_SINK@ | head -1'"
)

print("=== reconnect start 60% then phone-up 90%")
run(
    "bash -lc '"
    "export XDG_RUNTIME_DIR=/run/user/1000 PULSE_SERVER=unix:/run/user/1000/pulse/native "
    "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
    "PLAYER_EVENT=session_connected /var/lib/raspotify/onevent.sh; sleep 0.3; "
    "echo -n connect_mpc=; mpc volume; "
    "echo -n connect_sink=; pactl get-sink-volume @DEFAULT_SINK@ | head -1; "
    "sleep 2.2; "
    "PLAYER_EVENT=volume_changed VOLUME=58981 /var/lib/raspotify/onevent.sh; sleep 0.3; "
    "echo -n vol90_mpc=; mpc volume; "
    "echo -n vol90_sink=; pactl get-sink-volume @DEFAULT_SINK@ | head -1'"
)

print("=== ensure not fixed")
out = run("bash -lc 'tr \"\\0\" \" \" < /proc/$(pgrep -n librespot)/cmdline'")
ok = ("volume-ctrl log" in out) and ("volume-range 0" in out) and ("volume-ctrl fixed" not in out)
print("OK" if ok else "FAIL")
c.close()
sys.exit(0 if ok else 1)
