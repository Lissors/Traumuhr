#!/usr/bin/env python3
"""Stabilize traum-web.service (free :8080, start clean)."""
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
        HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )

    def run(cmd: str, t: int = 45) -> str:
        print(">>>", cmd[:130])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run("systemctl --user stop traum-web.service || true")
    time.sleep(0.5)
    run("pkill -9 -f traumuhr/run_web.py || true")
    time.sleep(1)
    run("ss -ltnp | grep 8080 || echo '8080 free'")
    run("systemctl --user reset-failed traum-web.service || true")
    run("systemctl --user start traum-web.service")
    time.sleep(2)
    run("systemctl --user is-active traum-web.service")
    run("systemctl --user show traum-web.service -p MainPID -p ActiveState -p SubState -p Result")
    run("ss -ltnp | grep 8080 || true")
    run("tail -30 /tmp/traum-web.log 2>/dev/null || true")
    run(
        "python3 -c \"import traceback;\n"
        "try:\n"
        "  import runpy\n"
        "  runpy.run_path('/home/li/Traumuhr_Raspberry/traumuhr/run_web.py', run_name='__not_main__')\n"
        "  from traumuhr import web, sound_events\n"
        "  print('import_ok', sound_events.PATH)\n"
        "except Exception:\n"
        "  traceback.print_exc()\n\""
    )
    # simpler import check
    run(
        "cd /home/li/Traumuhr_Raspberry && "
        "python3 -c 'from traumuhr import web, sound_events; print(\"ok\", sound_events.read_since(999999))'"
    )
    run("curl -sS -m 5 'http://127.0.0.1:8080/api/soundEvents?since=999999'; echo")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
