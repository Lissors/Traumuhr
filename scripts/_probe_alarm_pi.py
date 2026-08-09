#!/usr/bin/env python3
"""Alarm test on Pi via display app (configured av%, not full paplay)."""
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
        HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    remote = r"""
cd /home/li/Traumuhr_Raspberry && PYTHONPATH=/home/li/Traumuhr_Raspberry python3 - <<'PY'
from traumuhr import alarm_cfg
cfg = alarm_cfg.load()
av = int(cfg.get("av", 10))
ak = int(cfg.get("ak", 0))
path = alarm_cfg.resolve_alarm_path(ak)
gain = float(alarm_cfg.pct_to_gain(av))
print("av_pct", av, "gain", round(gain, 6), "ak", ak)
print("file", path.name if path else None)
PY
# Same path as Sounds-UI: display pygame mixer @ configured av
curl -sS -m 5 'http://127.0.0.1/api/alarmCmd?cmd=testAlarmStart' || \
  curl -sS -m 5 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStart'
echo
echo "alarm started (test, no overlay); stop with testStopAll if needed"
"""
    print(">>> alarm probe @ normal av")
    _, o, e = c.exec_command(remote, timeout=30)
    print((o.read() + e.read()).decode("utf-8", "replace"))
    time.sleep(1.5)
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
