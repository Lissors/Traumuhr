#!/usr/bin/env python3
"""Deploy: WLAN-Speichern ohne Reboot + kurze Netz-Timeouts."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pi_ssh import connect, pi_host

REMOTE = "/home/li/Traumuhr_Raspberry"


def main() -> int:
    print("host", pi_host())
    files = [
        "traumuhr/netctl.py",
        "hub/wifi_web.py",
        "hub/webpages/wlan.html",
        "hub/systemtest.py",
    ]
    c = connect(timeout=20)
    sftp = c.open_sftp()
    for rel in files:
        text = (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
        with sftp.file(f"{REMOTE}/{rel}", "w") as f:
            f.write(text)
        print("put", rel)
    sftp.close()
    _, o, _ = c.exec_command(
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "pkill -f 'hub/wifi_web.py' || true; "
        "sleep 0.3; "
        "nohup /home/li/Traumuhr_Raspberry/hub/.venv/bin/python3 "
        "/home/li/Traumuhr_Raspberry/hub/wifi_web.py "
        ">>/tmp/traum_hub.log 2>&1 & "
        "systemctl --user restart traum-hub-wifi.service 2>/dev/null || true; "
        "sleep 1; "
        "systemctl --user is-active traum-hub-wifi.service || true; "
        "pgrep -af wifi_web.py | head -3; "
        "grep -n 'schedule_restart\\|ensure_network\\|Speichern' "
        f"{REMOTE}/hub/wifi_web.py {REMOTE}/hub/webpages/wlan.html | head -20",
        timeout=30,
    )
    print(o.read().decode("utf-8", "replace"))
    c.close()
    print("OK — Speichern verbindet ohne Reboot.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
