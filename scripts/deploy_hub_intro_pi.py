#!/usr/bin/env python3
"""Deploy hub intro + systemtest + pi_kiosk.sh; restart traumuhr user service.

Host/Pass nur über Env (siehe scripts/pi_ssh.py) — keine Default-IP.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from pi_ssh import connect, pi_host  # noqa: E402

REMOTE = "/home/li/Traumuhr_Raspberry"


def main() -> int:
    print("Pi-Host:", pi_host())
    files = {
        f"{REMOTE}/hub/intro.py": (ROOT / "hub" / "intro.py").read_text(
            encoding="utf-8"
        ),
        f"{REMOTE}/hub/systemtest.py": (ROOT / "hub" / "systemtest.py").read_text(
            encoding="utf-8"
        ),
        f"{REMOTE}/hub/pi_kiosk.sh": (ROOT / "hub" / "pi_kiosk.sh").read_text(
            encoding="utf-8"
        ),
        f"{REMOTE}/traumuhr/netctl.py": (ROOT / "traumuhr" / "netctl.py").read_text(
            encoding="utf-8"
        ),
        f"{REMOTE}/traumuhr/app.py": (ROOT / "traumuhr" / "app.py").read_text(
            encoding="utf-8"
        ),
    }
    c = connect()
    sftp = c.open_sftp()
    for rpath, text in files.items():
        with sftp.file(rpath, "w") as f:
            f.write(text.replace("\r\n", "\n"))
        print("put", rpath)
    kiosk = files[f"{REMOTE}/hub/pi_kiosk.sh"].replace("\r\n", "\n")
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(kiosk)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    sftp.chmod(f"{REMOTE}/hub/pi_kiosk.sh", 0o755)
    sftp.close()

    _, o, _ = c.exec_command(
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "systemctl --user restart traumuhr.service; "
        "sleep 1; systemctl --user is-active traumuhr.service; "
        "grep -nE 'exec_intro|exec_systemtest' /home/li/run_traumuhr.sh",
        timeout=30,
    )
    print(o.read().decode("utf-8", "replace"))

    for i in range(40):
        time.sleep(1)
        _, o2, _ = c.exec_command(
            "ps -eo etime,cmd | grep -E 'intro.py|systemtest.py|menu.py' | grep -v grep || true",
            timeout=10,
        )
        line = o2.read().decode("utf-8", "replace").rstrip()
        if line:
            print(f"t+{i+1}s", line)
        if "menu.py" in line and i > 8:
            break
    _, o3, _ = c.exec_command(
        "tail -25 /tmp/traum_hub.log | grep -vE 'password|psk|Passwort' || true",
        timeout=10,
    )
    print(o3.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
