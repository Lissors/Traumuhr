#!/usr/bin/env python3
"""Emergency: stop all clock audio on the Pi (display mixer + Live)."""
from __future__ import annotations

import os
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or "192.168.2.159").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=10, allow_agent=False, look_for_keys=False
    )
    # 1) File-IPC like Sounds-UI — display app stops pygame mixer
    remote = r"""
cd /home/li/Traumuhr_Raspberry && PYTHONPATH=/home/li/Traumuhr_Raspberry python3 - <<'PY'
from traumuhr import alarm_cfg, sound_events
alarm_cfg.request_cmd("testStopAll")
alarm_cfg.request_cmd("testAlarmStop")
try:
    sound_events.publish_stop(target="all")
except TypeError:
    sound_events.publish_stop()
print("queued testStopAll")
PY
curl -sS -m 3 'http://127.0.0.1/api/alarmCmd?cmd=testStopAll' || true
curl -sS -m 3 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll' || true
echo
pkill -x paplay 2>/dev/null || true
pkill -x aplay 2>/dev/null || true
"""
    _, o, e = c.exec_command(remote, timeout=20)
    print((o.read() + e.read()).decode("utf-8", "replace"))
    time.sleep(1.2)
    _, o, e = c.exec_command(
        "curl -sS -m 3 'http://127.0.0.1/api/audioStatus' 2>/dev/null || "
        "curl -sS -m 3 'http://127.0.0.1:8080/api/audioStatus'",
        timeout=10,
    )
    print("audioStatus", (o.read() + e.read()).decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
