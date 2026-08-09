#!/usr/bin/env python3
"""Find why :80 serves old live.html; fix nginx / traum-web."""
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

    def run(cmd: str, t: int = 60) -> str:
        print(">>>", cmd[:140])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run("echo piin | sudo -S -p '' nginx -T 2>/dev/null | grep -nE 'live|8080|root |proxy_pass|server_name' | head -80")
    run("echo piin | sudo -S -p '' ls -la /etc/nginx/sites-enabled /etc/nginx/conf.d 2>/dev/null; echo piin | sudo -S -p '' find /etc/nginx -type f 2>/dev/null")
    # who listens on 80
    run("ss -ltnp | grep -E ':80|:8080' || true")
    run("echo piin | sudo -S -p '' ss -ltnp | grep -E ':80 |:8080' || true")
    # find duplicate live.html
    run("find /home/li -name 'live.html' 2>/dev/null")
    run("systemctl --user status traum-web.service --no-pager -l | head -40")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
