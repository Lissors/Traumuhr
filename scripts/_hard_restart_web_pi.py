#!/usr/bin/env python3
"""Hard-restart traum-web (PID often sticky) and verify /api/soundEvents."""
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
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )

    def run(cmd: str, t: int = 60) -> str:
        print(">>>", cmd[:140])
        _, o, e = c.exec_command(cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run("systemctl --user list-units --type=service --all 2>/dev/null | grep -iE 'traum|web' || true")
    run("ss -ltnp | grep -E ':8080|:8085' || netstat -ltnp 2>/dev/null | grep 8080 || true")
    run("kill -9 1095 2>/dev/null; kill -9 $(pgrep -f 'traumuhr/run_web.py') 2>/dev/null; sleep 1; pgrep -af run_web.py || echo no_web")
    run(
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "cd /home/li/Traumuhr_Raspberry && "
        "nohup /usr/bin/python3 -u traumuhr/run_web.py >>/tmp/traum-web.log 2>&1 & "
        "echo started:$!; sleep 2"
    )
    run("pgrep -af run_web.py || true")
    run("ss -ltnp | grep 8080 || true")
    run("curl -sS -m 5 http://127.0.0.1:8080/api/soundEvents?since=40; echo")
    run("curl -sS -m 3 -o /dev/null -w 'live=%{http_code}\\n' http://127.0.0.1:8080/live")
    run("curl -sS -m 3 -o /dev/null -w 'status=%{http_code}\\n' http://127.0.0.1:8080/api/status")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
