#!/usr/bin/env python3
"""Sync live.html to nginx www root; fix traum-web crash-loop."""
from __future__ import annotations

import os
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or "192.168.2.159").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
ENV = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)
REMOTE = "/home/li/Traumuhr_Raspberry"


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
    sftp = c.open_sftp()

    # Ensure repo copy is current
    live = (ROOT / "traumuhr/webpages/live.html").read_text(encoding="utf-8")
    live = live.replace("\r\n", "\n")
    with sftp.file(f"{REMOTE}/traumuhr/webpages/live.html", "w") as f:
        f.write(live)
    print("put repo live.html", len(live))

    # Also sync other pages that nginx may serve statically
    www_pages = [
        "live.html",
        "index.html",
        "uhr.html",
        "video.html",
        "sd.html",
        "sounds.html",
        "zeit.html",
        "i18n.js",
    ]
    for name in www_pages:
        local = ROOT / "traumuhr/webpages" / name
        if not local.is_file():
            print("skip missing", name)
            continue
        text = local.read_text(encoding="utf-8").replace("\r\n", "\n")
        # i18n.js is under webpages
        with sftp.file(f"{REMOTE}/traumuhr/webpages/{name}", "w") as f:
            f.write(text)
        print("ensured repo", name, len(text))

    sftp.close()

    def run(cmd: str, t: int = 90) -> str:
        print(">>>", cmd[:140])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    # Copy webpages into nginx document root
    run(
        "echo piin | sudo -S -p '' bash -lc '"
        "mkdir -p /var/www/traumuhr && "
        "cp -a /home/li/Traumuhr_Raspberry/traumuhr/webpages/. /var/www/traumuhr/ && "
        "chown -R www-data:www-data /var/www/traumuhr && "
        "ls -la /var/www/traumuhr/live.html && "
        "grep -c audioBtn /var/www/traumuhr/live.html"
        "'"
    )

    # Why traum-web crashes
    run(
        "journalctl --user -u traum-web.service -n 40 --no-pager || true"
    )
    run(
        "ss -ltnp | grep 8080 || true; "
        "pgrep -af run_web.py || true"
    )
    # Free port 8080 leftovers then restart service
    run(
        "pkill -9 -f '/home/li/Traumuhr_Raspberry/traumuhr/run_web.py' || true; "
        "sleep 1; "
        "systemctl --user reset-failed traum-web.service || true; "
        "systemctl --user restart traum-web.service; "
        "sleep 2; "
        "systemctl --user is-active traum-web.service; "
        "systemctl --user show traum-web.service -p MainPID -p ActiveState"
    )
    run(
        "curl -sS -m 5 http://127.0.0.1/live | grep -E 'audioBtn|Ton an' | head -5 || echo STILL_OLD"
    )
    run(
        "curl -sS -m 5 'http://127.0.0.1/api/soundEvents?since=999999'; echo"
    )
    run(
        "systemctl --user restart traumuhr.service; sleep 2; "
        "systemctl --user is-active traumuhr.service"
    )
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
