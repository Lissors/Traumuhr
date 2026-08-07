#!/usr/bin/env python3
"""Deploy Zurück→Spotify-disconnect in session + hub; reload running session."""
from __future__ import annotations
import os

import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    for local, remote in (
        (ROOT / "multimedia" / "session.py", "/home/li/Traumuhr_Raspberry/multimedia/session.py"),
        (ROOT / "hub" / "menu.py", "/home/li/Traumuhr_Raspberry/hub/menu.py"),
    ):
        sftp.put(str(local), remote)
        print(f"ok {remote}", flush=True)
    sftp.close()
    # laufende Session beenden → Hub; nächstes Multimedia hat neuen Code
    # Hub selbst neu laden (damit Post-Clear auch aktiv ist)
    _, o, e = c.exec_command(
        r"""
pkill -f traum-chromium-mm || true
pkill -f 'multimedia/session.py' || true
# Hub neu starten mit aktuellem menu.py
pkill -f 'hub/menu.py' || true
sleep 0.6
WD=wayland-0
[ -S /run/user/1000/wayland-0 ] || WD=wayland-1
nohup env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=$WD HUB_FULLSCREEN=1 \
  bash /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh >/tmp/traum-hub-restart.log 2>&1 &
sleep 1.5
# Spotify schonmal clearen (falls gerade verbunden)
curl -s -o /dev/null -w 'clear=%{http_code}\n' http://127.0.0.1:8081/traum/clear || true
pgrep -af 'hub/menu.py' | head -3
""",
        timeout=30,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    err = e.read().decode("utf-8", "replace")
    if err:
        print(err, flush=True)
    c.close()


if __name__ == "__main__":
    main()
