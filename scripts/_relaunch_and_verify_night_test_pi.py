#!/usr/bin/env python3
"""Relaunch Traumuhr display via hub-launcher, then verify night-test unmute."""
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


def sh(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


print("status before:", sh("curl -sS http://127.0.0.1:8083/status"))
print(
    "goto traumuhr:",
    sh(
        "curl -sS -X POST http://127.0.0.1:8083/goto "
        "-H 'Content-Type: application/json' "
        "-d '{\"app\":\"traumuhr\"}'"
    ),
)
for i in range(20):
    time.sleep(1)
    ps = sh("pgrep -af 'python3 -m traumuhr' || true")
    print(f"wait {i+1}s:", ps or "(no traumuhr)")
    if "python3 -m traumuhr" in ps:
        break
else:
    print("FAIL: traumuhr did not start")
    c.close()
    sys.exit(1)

time.sleep(2)
print("hub log:")
print(sh("tail -n 15 /tmp/traum_hub.log"))
# clear any leftover cmds from earlier
sh("rm -f /home/li/Traumuhr_Raspberry/assets/alarm_cmd.txt")

for kind, cmd in (
    ("chime", "testChimeStart"),
    ("tick", "testTickStart"),
    ("alarm", "testAlarmStart"),
):
    print(f"\n=== {kind} night-mute sim ===")
    print(
        "mute:",
        sh(
            "wpctl set-volume @DEFAULT_AUDIO_SINK@ 0; "
            "wpctl set-mute @DEFAULT_AUDIO_SINK@ 1; "
            "wpctl get-volume @DEFAULT_AUDIO_SINK@"
        ),
    )
    print("start:", sh(f"curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd={cmd}'"))
    saw_unmute = False
    saw_busy = False
    for i in range(8):
        time.sleep(0.6)
        st = sh(
            "curl -sS -H 'Accept: application/json' "
            "http://127.0.0.1:8080/api/audioStatus"
        )
        sink = sh("wpctl get-volume @DEFAULT_AUDIO_SINK@")
        print(f"  t+{0.6*(i+1):.1f}s", st, "|", sink)
        if "MUTED" not in sink and "Volume: 0.00" not in sink:
            saw_unmute = True
        if '"busy": true' in st or '"test_mode": "' in st:
            if "null" not in st.split("test_mode")[-1][:20]:
                saw_busy = True
            if '"busy": true' in st:
                saw_busy = True
    print("stop:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
    time.sleep(1.0)
    print("RESULT", kind, "unmute=", saw_unmute, "active=", saw_busy)

print("\nlog after tests:")
print(sh("tail -n 40 /tmp/traum_hub.log"))
print("final status:", sh("curl -sS http://127.0.0.1:8083/status"))
c.close()
