#!/usr/bin/env python3
"""Restart traum-web on Pi and verify live audio API."""
from __future__ import annotations

import os
import sys
import time

import paramiko

HOST = (
    os.environ.get("TRAUMUHR_PI_HOST")
    or os.environ.get("TRAUMUHR_PI_HOSTNAME")
    or "192.168.2.159"
).strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )

    def run(cmd: str, t: int = 60) -> str:
        print(">>>", cmd[:120])
        _, o, e = c.exec_command(cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run("ls -la /home/li/Traumuhr_Raspberry/traumuhr/sound_events.py /home/li/Traumuhr_Raspberry/traumuhr/webpages/live.html")
    run("pgrep -af run_web.py || true")
    run("pkill -f '/home/li/Traumuhr_Raspberry/traumuhr/run_web.py' || true")
    time.sleep(1.5)
    run("pgrep -af run_web.py || echo no_web")
    run(
        "cd /home/li/Traumuhr_Raspberry && "
        "nohup /usr/bin/python3 -u traumuhr/run_web.py >>/tmp/traum-web.log 2>&1 & "
        "echo started:$!"
    )
    time.sleep(2)
    run("pgrep -af run_web.py || true")
    run("curl -sS -m 5 http://127.0.0.1:8080/api/soundEvents?since=0; echo")
    run("curl -sS -m 3 -o /dev/null -w 'live=%{http_code}\\n' http://127.0.0.1:8080/live")
    # smoke: publish event from display-side module on Pi
    run(
        "cd /home/li/Traumuhr_Raspberry && python3 -c "
        "\"from traumuhr import sound_events; "
        "print(sound_events.publish_tick(which='tick', vol=0.2)); "
        "print(sound_events.read_since(0))\""
    )
    run("curl -sS -m 5 http://127.0.0.1:8080/api/soundEvents?since=0; echo")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
