#!/usr/bin/env python3
"""Diagnose Live page + soundEvents via nginx vs :8080."""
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

    def run(cmd: str, t: int = 40) -> str:
        print(">>>", cmd[:130])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run(
        "grep -n 'audioBtn\\|soundEvents\\|Ton an' "
        "/home/li/Traumuhr_Raspberry/traumuhr/webpages/live.html | head -20"
    )
    run(
        "curl -sS -m 5 http://127.0.0.1:8080/live | "
        "grep -E 'audioBtn|soundEvents|Ton an|audio-row' | head -20 || echo NONE_8080"
    )
    run(
        "curl -sS -m 5 http://127.0.0.1/live | "
        "grep -E 'audioBtn|soundEvents|Ton an|audio-row' | head -20 || echo NONE_80"
    )
    run(
        "curl -sS -m 5 -o /dev/null -w '8080=%{http_code} 80=%{http_code}\\n' "
        "http://127.0.0.1:8080/live http://127.0.0.1/live"
    )
    run(
        "grep -RIn --include='*.conf' 'live\\|8080\\|proxy_pass' "
        "/etc/nginx 2>/dev/null | head -50"
    )
    run("systemctl --user is-active traum-web.service traumuhr.service")
    run("curl -sS -m 5 'http://127.0.0.1:8080/api/soundEvents?since=999999'; echo")
    run("curl -sS -m 5 'http://127.0.0.1/api/soundEvents?since=999999'; echo || true")
    # mtime of served file vs web process start
    run(
        "stat /home/li/Traumuhr_Raspberry/traumuhr/webpages/live.html; "
        "systemctl --user show traum-web.service -p ActiveEnterTimestamp -p MainPID"
    )
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
