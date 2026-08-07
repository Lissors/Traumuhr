#!/usr/bin/env python3
"""Fix double second-tick: one menu, one traumuhr; sync run_traumuhr.sh."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
menu = (ROOT / "hub" / "menu.py").read_text(encoding="utf-8")
kiosk = (ROOT / "hub" / "pi_kiosk.sh").read_text(encoding="utf-8")
assert "Nie zwei Display-Instanzen" in menu
assert "Nur ein Hub-Menü" in kiosk

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
with sftp.file("/tmp/hub_menu.py", "w") as f:
    f.write(menu.replace("\r\n", "\n"))
with sftp.file("/tmp/pi_kiosk.sh", "w") as f:
    f.write(kiosk.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/hub_menu.py "$REPO/hub/menu.py"
install -m 755 -o li -g li /tmp/pi_kiosk.sh "$REPO/hub/pi_kiosk.sh"
# Autostart-Skript = aktuelles pi_kiosk (war veraltet!)
install -m 755 /tmp/pi_kiosk.sh /home/li/run_traumuhr.sh
chown li:li /home/li/run_traumuhr.sh

export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
export WAYLAND_DISPLAY=wayland-0
export DISPLAY=:0

# Doppel-Menüs + doppelte Traumuhr beenden, Hub einmal neu
pkill -f '[-]m traumuhr($| )' || true
pkill -f 'hub/menu.py' || true
sleep 0.8

# traumuhr.service neu (startet run_traumuhr.sh → ein Menü)
sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traumuhr.service || true
sleep 2.5

echo menus=$(pgrep -c -f 'hub/menu.py' || echo 0)
echo traumuhr=$(pgrep -c -f '[-]m traumuhr($| )' || echo 0)
pgrep -af 'hub/menu.py|[-]m traumuhr' || true
echo sinks=$(pactl list short sink-inputs 2>/dev/null | wc -l)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(60)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
