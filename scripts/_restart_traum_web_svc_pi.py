#!/usr/bin/env python3
"""Restart traum-web.service and verify /api/soundEvents."""
from __future__ import annotations

import os

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or "192.168.2.159").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
ENV = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)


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

    def run(cmd: str, t: int = 45) -> str:
        print(">>>", cmd[:140])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run("systemctl --user restart traum-web.service")
    run("systemctl --user is-active traum-web.service; sleep 1")
    run("curl -sS -m 5 http://127.0.0.1:8080/api/soundEvents?since=40; echo")
    run("curl -sS -m 3 -o /dev/null -w 'live=%{http_code}\\n' http://127.0.0.1:8080/live")
    run("curl -sS -m 3 -o /dev/null -w 'status=%{http_code}\\n' http://127.0.0.1:8080/api/status")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
