#!/usr/bin/env python3
"""Deploy Boot-Flow (Intro/Systemtest/AP) + nmbd-Bootbremse + hub-wifi Unit fix."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pi_ssh import connect, pi_host, pi_pass  # noqa: E402

REMOTE = "/home/li/Traumuhr_Raspberry"

FIX_SH = r"""#!/bin/bash
set -euo pipefail

# nmbd: NetBIOS hängt ~90s beim Boot — smbd (Musik) bleibt
systemctl stop nmbd.service 2>/dev/null || true
systemctl disable nmbd.service 2>/dev/null || true
systemctl mask nmbd.service 2>/dev/null || true
systemctl enable smbd.service 2>/dev/null || true
systemctl restart smbd.service 2>/dev/null || true
echo "NMBD=$(systemctl is-enabled nmbd.service 2>&1 || true)"
echo "SMBD=$(systemctl is-active smbd.service 2>&1 || true)"

# hub-wifi Unit: entferntes uebersetzer/.venv ersetzen
UNIT=/home/li/.config/systemd/user/traum-hub-wifi.service
mkdir -p /home/li/.config/systemd/user
cat > "$UNIT" <<'EOF'
[Unit]
Description=Traumuhr Hub WLAN setup web (:8085)
After=network.target

[Service]
Type=simple
WorkingDirectory=/home/li/Traumuhr_Raspberry
Environment=PYTHONPATH=/home/li/Traumuhr_Raspberry
ExecStart=/home/li/Traumuhr_Raspberry/hub/.venv/bin/python3 /home/li/Traumuhr_Raspberry/hub/wifi_web.py
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
EOF
chown li:li "$UNIT"
echo WIFI_UNIT_OK
"""


def main() -> int:
    print("Pi-Host:", pi_host())
    files = {
        f"{REMOTE}/hub/intro.py": ROOT / "hub" / "intro.py",
        f"{REMOTE}/hub/systemtest.py": ROOT / "hub" / "systemtest.py",
        f"{REMOTE}/hub/pi_kiosk.sh": ROOT / "hub" / "pi_kiosk.sh",
        f"{REMOTE}/traumuhr/netctl.py": ROOT / "traumuhr" / "netctl.py",
        f"{REMOTE}/traumuhr/app.py": ROOT / "traumuhr" / "app.py",
    }
    c = connect()
    sftp = c.open_sftp()
    for rpath, local in files.items():
        text = local.read_text(encoding="utf-8").replace("\r\n", "\n")
        with sftp.file(rpath, "w") as f:
            f.write(text)
        print("put", rpath)

    kiosk = (ROOT / "hub" / "pi_kiosk.sh").read_text(encoding="utf-8").replace(
        "\r\n", "\n"
    )
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(kiosk)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    sftp.chmod(f"{REMOTE}/hub/pi_kiosk.sh", 0o755)

    with sftp.file("/tmp/traum_fix_boot.sh", "w") as f:
        f.write(FIX_SH)
    sftp.chmod("/tmp/traum_fix_boot.sh", 0o755)
    sftp.close()

    pw = pi_pass()
    _, o, e = c.exec_command(
        f"echo {pw} | sudo -S bash /tmp/traum_fix_boot.sh",
        timeout=60,
    )
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err.strip():
        print(err[-500:])

    _, o2, _ = c.exec_command(
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "systemctl --user daemon-reload; "
        "systemctl --user enable traum-hub-wifi.service; "
        "systemctl --user restart traum-hub-wifi.service; "
        "sleep 1; systemctl --user is-active traum-hub-wifi.service; "
        "systemctl --user restart traumuhr.service; "
        "sleep 1; systemctl --user is-active traumuhr.service; "
        "grep -nE 'exec_intro|exec_systemtest|SYS_RC|exec_traumuhr' /home/li/run_traumuhr.sh",
        timeout=40,
    )
    print(o2.read().decode("utf-8", "replace"))

    for i in range(35):
        time.sleep(1)
        _, o3, _ = c.exec_command(
            "ps -eo etime,cmd | grep -E 'intro.py|systemtest.py|menu.py' | grep -v grep || true",
            timeout=10,
        )
        line = o3.read().decode("utf-8", "replace").rstrip()
        if line:
            print(f"t+{i+1}s", line)
        if "menu.py" in line and i > 6:
            break

    _, o4, _ = c.exec_command(
        "systemctl is-enabled nmbd.service 2>&1 || true; "
        "systemctl --user is-active traum-hub-wifi.service; "
        "tail -15 /tmp/traum_hub.log | grep -vE 'password|psk|Passwort' || true",
        timeout=15,
    )
    print(o4.read().decode("utf-8", "replace"))
    c.close()
    print("Fertig: Boot-Flow deployed, nmbd maskiert, hub-wifi Unit gefixt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
