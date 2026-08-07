#!/usr/bin/env python3
"""Deploy: WLAN-Speichern = ESP.restart (kein Soft-Reconnect)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pi_ssh import connect, pi_host

REMOTE = "/home/li/Traumuhr_Raspberry"


def main() -> int:
    print("host", pi_host())
    files = ["hub/wifi_web.py", "hub/webpages/wlan.html"]
    c = connect(timeout=20)
    sftp = c.open_sftp()
    for rel in files:
        text = (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
        with sftp.file(f"{REMOTE}/{rel}", "w") as f:
            f.write(text)
        print("put", rel)
    sftp.close()
    cmd = (
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "systemctl --user restart traum-hub-wifi.service; "
        "sleep 1; "
        "systemctl --user is-active traum-hub-wifi.service; "
        f"grep -nE 'schedule_restart|ensure_network|Neustart|Verbinden' "
        f"{REMOTE}/hub/wifi_web.py {REMOTE}/hub/webpages/wlan.html | head -30"
    )
    _, o, e = c.exec_command(cmd, timeout=30)
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err.strip():
        print("ERR", err)
    c.close()
    print("OK — Speichern = Reboot wie ESP.restart")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
