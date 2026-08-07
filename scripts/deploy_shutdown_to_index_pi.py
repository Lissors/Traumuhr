#!/usr/bin/env python3
"""Deploy index.html + uhr.html: Ausschalten nur noch im Hauptmenü."""
from __future__ import annotations
import os

import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")
REPO = "/home/li/Traumuhr_Raspberry"

index = (ROOT / "traumuhr" / "webpages" / "index.html").read_text(encoding="utf-8")
uhr = (ROOT / "traumuhr" / "webpages" / "uhr.html").read_text(encoding="utf-8")
assert "btnShutdown" in index
assert "/api/shutdown" in index
assert "btnShutdown" not in uhr

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username=USER, password=PASS, timeout=20, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
for name, text in (("index.html", index), ("uhr.html", uhr)):
    with sftp.file(f"/tmp/{name}", "w") as f:
        f.write(text.replace("\r\n", "\n"))
sftp.close()

cmd = f"""
install -m 644 -o li -g li /tmp/index.html {REPO}/traumuhr/webpages/index.html &&
install -m 644 -o li -g li /tmp/uhr.html {REPO}/traumuhr/webpages/uhr.html &&
echo piin | sudo -S install -m 644 /tmp/index.html /var/www/traumuhr/index.html &&
echo piin | sudo -S install -m 644 /tmp/uhr.html /var/www/traumuhr/uhr.html &&
grep -c btnShutdown /var/www/traumuhr/index.html &&
grep -c btnShutdown /var/www/traumuhr/uhr.html || true
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
print("DONE")
