#!/usr/bin/env python3
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def sh(cmd: str, t: int = 25) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


print("mute:", sh("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0; wpctl set-mute @DEFAULT_AUDIO_SINK@ 1; wpctl get-volume @DEFAULT_AUDIO_SINK@"))
print("start:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'"))
for i in range(8):
    time.sleep(0.6)
    st = sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus")
    sink = sh("wpctl get-volume @DEFAULT_AUDIO_SINK@")
    print(f"t+{0.6*(i+1):.1f}s", st, "|", sink)
print("stop:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.0)
print(
    "after",
    sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"),
    sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"),
)
print("log:")
print(sh("tail -n 30 /tmp/traum_hub.log"))
print("gain:")
print(
    sh(
        "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 - <<'PY'\n"
        "from traumuhr import alarm_cfg\n"
        "from datetime import datetime\n"
        "cfg = alarm_cfg.load()\n"
        "print('gains', {p: round(alarm_cfg.pct_to_gain(p), 6) for p in (0,1,2,10,31,100)})\n"
        "night = datetime.now().replace(hour=23, minute=30)\n"
        "day = datetime.now().replace(hour=12, minute=0)\n"
        "print('night chime/tick', alarm_cfg.chime_volume_pct(cfg, night), alarm_cfg.tick_volume_pct(cfg, night))\n"
        "print('day chime/tick', alarm_cfg.chime_volume_pct(cfg, day), alarm_cfg.tick_volume_pct(cfg, day))\n"
        "print('cv/cn/tv/tn/av', cfg.get('cv'), cfg.get('cn'), cfg.get('tv'), cfg.get('tn'), cfg.get('av'))\n"
        "PY"
    )
)

# tick + alarm quick
for kind, cmd in (("tick", "testTickStart"), ("alarm", "testAlarmStart")):
    print(f"\n=== {kind} ===")
    print("mute:", sh("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0; wpctl set-mute @DEFAULT_AUDIO_SINK@ 1; wpctl get-volume @DEFAULT_AUDIO_SINK@"))
    print("start:", sh(f"curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd={cmd}'"))
    time.sleep(1.8)
    print("status:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
    print("sink:", sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"))
    print("stop:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
    time.sleep(0.8)

print("final log:")
print(sh("tail -n 40 /tmp/traum_hub.log"))
c.close()
