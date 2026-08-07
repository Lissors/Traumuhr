#!/usr/bin/env python3
"""Deploy /wlan: Hauptmenü blue button label."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
html = (ROOT / "hub" / "webpages" / "wlan.html").read_text(encoding="utf-8")
assert ">Hauptmenü</button>" in html
assert "← Hauptmenü" not in html
assert "background: var(--blue)" in html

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
with sftp.file("/tmp/hub-wlan.html", "w") as f:
    f.write(html.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/hub-wlan.html "$REPO/hub/webpages/wlan.html"
echo label=$(curl -s http://127.0.0.1:8085/wlan | grep -oE '← Hauptmenü|>Hauptmenü</button>' | head -3 | tr '\n' '|')
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
_, o, e = c.exec_command(f"echo {b64} | base64 -d | bash", timeout=25)
print(o.read().decode("utf-8", "replace"))
err = e.read().decode("utf-8", "replace")
if err.strip():
    print(err)
c.close()
