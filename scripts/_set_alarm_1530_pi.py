#!/usr/bin/env python3
"""Set a real alarm for 15:30 today on the Pi (enable aa + today's weekday)."""
from __future__ import annotations

import json
import os
import urllib.request

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or "192.168.2.159").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
WHEN = os.environ.get("TRAUMUHR_ALARM_TIME", "15:30").strip()


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=10, allow_agent=False, look_for_keys=False
    )
    remote = rf"""
python3 - <<'PY'
import json, urllib.request
from datetime import datetime

# weekday: Mon=0 .. Sun=6 (same as Traumuhr)
now = datetime.now()
day = now.weekday()
when = {WHEN!r}
print("now", now.isoformat(timespec="seconds"), "weekday", day, "set", when)

# load current
with urllib.request.urlopen("http://127.0.0.1/api/getAlarm", timeout=5) as r:
    cfg = json.loads(r.read().decode())
times = list(cfg.get("times") or ["07:00"] * 7)
while len(times) < 7:
    times.append("07:00")
times[day] = when
ad = int(cfg.get("ad", 0)) | (1 << day)
patch = {{"aa": 1, "ad": ad, "times": times}}
req = urllib.request.Request(
    "http://127.0.0.1/api/setAlarm",
    data=json.dumps(patch).encode(),
    headers={{"Content-Type": "application/json"}},
    method="POST",
)
with urllib.request.urlopen(req, timeout=5) as r:
    saved = json.loads(r.read().decode())
print("aa", saved.get("aa"), "ad", saved.get("ad"), "times", saved.get("times"))
print("OK alarm armed for", when, "day", day)
PY
"""
    print(">>> arm real alarm", WHEN)
    _, o, e = c.exec_command(remote, timeout=20)
    print((o.read() + e.read()).decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
