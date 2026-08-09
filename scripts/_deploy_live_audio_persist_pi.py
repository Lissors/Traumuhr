#!/usr/bin/env python3
"""Deploy Live audio persistence + sticky active to Pi (repo + nginx www)."""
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

FILES = [
    "traumuhr/webpages/live.html",
    "traumuhr/sound_events.py",
    "traumuhr/i18n.py",
]


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    sftp = c.open_sftp()
    for rel in FILES:
        local = ROOT / rel
        text = local.read_text(encoding="utf-8").replace("\r\n", "\n")
        remote = f"{REMOTE}/{rel}"
        with sftp.file(remote, "w") as f:
            f.write(text)
        print("put", rel, len(text))
    sftp.close()

    def run(cmd: str, t: int = 60) -> str:
        print(">>>", cmd[:120])
        _, o, e = c.exec_command(ENV + cmd, timeout=t)
        out = (o.read() + e.read()).decode("utf-8", "replace")
        if out.strip():
            print(out.rstrip())
        return out

    run(
        "echo piin | sudo -S -p '' bash -lc '"
        "cp -a /home/li/Traumuhr_Raspberry/traumuhr/webpages/live.html "
        "/var/www/traumuhr/live.html && "
        "chown www-data:www-data /var/www/traumuhr/live.html && "
        "grep -c traum_live_audio_on /var/www/traumuhr/live.html'"
    )
    # traum-web: read_since active; display: publish sticky active
    run("systemctl --user restart traum-web.service")
    run("systemctl --user restart traumuhr.service")
    run(
        "sleep 2; curl -sS -m 3 'http://127.0.0.1/api/soundEvents?since=0' | "
        "python3 -c \"import sys,json; d=json.load(sys.stdin); "
        "print('keys', sorted(d.keys())); print('active', d.get('active'))\""
    )
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
