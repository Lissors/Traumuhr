#!/usr/bin/env python3
"""Deploy hub menu.py with oval portrait; restart hub menu."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = Path(__file__).resolve().parents[1]
PASS = "piin"
menu = (REPO / "hub" / "menu.py").read_text(encoding="utf-8").replace("\r\n", "\n")
assert "ellipse" in menu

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
with sftp.file("/home/li/Traumuhr_Raspberry/hub/menu.py", "w") as f:
    f.write(menu)
sftp.close()
print("put menu.py")

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
echo oval=$(grep -c ellipse "$REPO/hub/menu.py")
pkill -f '/hub/menu.py' || true
sleep 0.6
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=wayland-0
export DISPLAY=:0
export XCURSOR_THEME=traum-invisible
export XCURSOR_SIZE=32
PY="$REPO/hub/.venv/bin/python3"; [ -x "$PY" ] || PY=/usr/bin/python3
nohup "$PY" "$REPO/hub/menu.py" --fullscreen \
  >/tmp/hub-menu-oval.log 2>&1 &
sleep 1.4
pgrep -af 'hub/menu.py' | head -2 || true
tail -n 15 /tmp/hub-menu-oval.log || true
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
# als user li (Display/Wayland)
_, o, e = c.exec_command(f"echo {b64} | base64 -d | bash", timeout=30)
print(o.read().decode("utf-8", "replace"))
err = e.read().decode("utf-8", "replace")
if err.strip():
    print(err)
c.close()
