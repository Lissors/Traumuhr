#!/usr/bin/env python3
"""Verify port-80 live + soundEvents; ensure traum-web healthy."""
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
        HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )

    def run(cmd: str, t: int = 40) -> str:
        print(">>>", cmd[:120])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run("systemctl --user is-active traum-web.service traumuhr.service")
    run("systemctl --user show traum-web.service -p MainPID -p ActiveState -p SubState")
    run("ss -ltnp | grep 8080 || true")
    run("curl -sS -m 5 -o /dev/null -w '80live=%{http_code} 80api=%{http_code}\\n' http://127.0.0.1/live http://127.0.0.1/api/soundEvents?since=0")
    run("curl -sS -m 5 'http://127.0.0.1/api/soundEvents?since=0' | head -c 200; echo")
    # if web down, start cleanly
    st = run("systemctl --user is-active traum-web.service")
    if "active" not in st or "activating" in st or "failed" in st:
        run(
            "pkill -9 -f traumuhr/run_web.py || true; sleep 1; "
            "systemctl --user reset-failed traum-web.service; "
            "systemctl --user start traum-web.service; sleep 2; "
            "systemctl --user is-active traum-web.service; "
            "curl -sS -m 5 'http://127.0.0.1/api/soundEvents?since=999999'"
        )
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
