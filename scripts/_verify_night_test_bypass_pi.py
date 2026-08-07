#!/usr/bin/env python3
"""Simulate night panel silence, then verify sound tests unmute + play."""
from __future__ import annotations
import os

import json
import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def sh(cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


print("=== BEFORE: sink ===")
print(sh("wpctl get-volume @DEFAULT_AUDIO_SINK@; wpctl status | sed -n '/Sinks:/,/Sources:/p'"))

print("\n=== Simulate night silence (mute + vol0; keep profile if possible) ===")
# Soft simulation: mute+0 without destroying profile (safer than full panel cycle)
print(sh("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0; wpctl set-mute @DEFAULT_AUDIO_SINK@ 1; wpctl get-volume @DEFAULT_AUDIO_SINK@"))

print("\n=== Start chime test ===")
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'"))
time.sleep(2.5)
print("status:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
print("sink after test:", sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"))
print("test status file:", sh("cat /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json"))
print("recent log:")
print(
    sh(
        "journalctl --user -u traum* --no-pager -n 5 2>/dev/null; "
        "dmesg 2>/dev/null | tail -1; "
        "ps -p $(pgrep -f 'python3 -m traumuhr' | head -1) -o pid= 2>/dev/null; "
        "tail -n 40 /tmp/traum*.log 2>/dev/null; "
        "ls /tmp/*traum* 2>/dev/null; "
        # Display app prints to its stdout — try common launcher logs
        "for f in /tmp/traum-display.log /tmp/traumuhr.log /home/li/.local/share/traum*.log; "
        "do [ -f \"$f\" ] && echo FILE:$f && tail -n 30 \"$f\"; done; "
        "true"
    )
)

# Grep process stdout via /proc if possible is hard; use journal of hub
print(
    sh(
        "grep -aE 'Audio: play|Chime:|Panel:|Test-Wake|sample-gain' "
        "/proc/$(pgrep -f 'python3 -m traumuhr' | head -1)/fd/1 2>/dev/null | tail -20 || "
        "echo 'no stdout fd'; "
        "ls -l /proc/$(pgrep -f 'python3 -m traumuhr' | head -1)/fd/1 2>/dev/null"
    )
)

print("\n=== Stop all ===")
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.2)
print("status after stop:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
print("sink after stop:", sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"))

print("\n=== Tick test after re-mute ===")
print(sh("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0; wpctl set-mute @DEFAULT_AUDIO_SINK@ 1; wpctl get-volume @DEFAULT_AUDIO_SINK@"))
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStart'"))
time.sleep(2.0)
print("status:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
print("sink:", sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"))
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.0)

print("\n=== Alarm test after re-mute ===")
print(sh("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0; wpctl set-mute @DEFAULT_AUDIO_SINK@ 1"))
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStart'"))
time.sleep(2.0)
print("status:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
print("sink:", sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"))
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.5)
print("final status:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
print("final sink:", sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"))
print("final test file:", sh("cat /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json"))

# Confirm pct_to_gain math on Pi
print("\n=== pct_to_gain sanity ===")
print(
    sh(
        "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 - <<'PY'\n"
        "from traumuhr import alarm_cfg\n"
        "for p in (0,1,2,10,31,100):\n"
        "    print(p, round(alarm_cfg.pct_to_gain(p), 6))\n"
        "cfg=alarm_cfg.load()\n"
        "print('cfg cv/cn/tv/tn/av', cfg.get('cv'), cfg.get('cn'), cfg.get('tv'), cfg.get('tn'), cfg.get('av'))\n"
        "from datetime import datetime, time as dtime\n"
        "night=datetime.now().replace(hour=23, minute=30)\n"
        "print('chime_vol night', alarm_cfg.chime_volume_pct(cfg, night))\n"
        "print('tick_vol night', alarm_cfg.tick_volume_pct(cfg, night))\n"
        "day=datetime.now().replace(hour=12, minute=0)\n"
        "print('chime_vol day', alarm_cfg.chime_volume_pct(cfg, day))\n"
        "print('tick_vol day', alarm_cfg.tick_volume_pct(cfg, day))\n"
        "PY"
    )
)

print("\nVERIFY DONE")
c.close()
