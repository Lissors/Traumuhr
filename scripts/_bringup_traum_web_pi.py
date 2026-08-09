#!/usr/bin/env python3
"""Bring :8080 traum-web back up after www sync (avoid hung systemctl stop)."""
from __future__ import annotations

import os
import time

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
        HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False
    )

    def run(cmd: str, t: int = 25) -> str:
        print(">>>", cmd[:120])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        # short timeout per channel read via get_transport
        o.channel.settimeout(t)
        try:
            out = (o.read() + e.read()).decode("utf-8", "replace")
        except Exception as ex:
            out = f"(read timeout/err: {ex})"
        if out.strip():
            print(out.rstrip())
        return out

    run("cat /home/li/.config/systemd/user/traum-web.service")
    run("pkill -9 -f traumuhr/run_web.py || true")
    time.sleep(1)
    run("ss -ltnp | grep 8080 || echo free")
    # start via systemd without waiting forever
    run("systemctl --user reset-failed traum-web.service || true")
    run("systemctl --user start --no-block traum-web.service || true")
    time.sleep(2)
    st = run("systemctl --user is-active traum-web.service || true")
    if "active" not in st or "activating" in st:
        run(
            "cd /home/li/Traumuhr_Raspberry && "
            "nohup /usr/bin/python3 -u traumuhr/run_web.py >>/tmp/traum-web.log 2>&1 & "
            "echo nohup:$!"
        )
        time.sleep(1.5)
    run("ss -ltnp | grep 8080 || true")
    run("pgrep -af run_web.py || true")
    run("curl -sS -m 5 'http://127.0.0.1/api/soundEvents?since=999999'; echo")
    run("curl -sS -m 5 http://127.0.0.1/live | grep -c audioBtn; echo")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
