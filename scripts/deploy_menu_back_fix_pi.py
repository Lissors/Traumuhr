#!/usr/bin/env python3
import os
"""Portal HTML: Hauptmenü-Zurück + zuverlässiges Hub-goto."""
import base64
import sys
from pathlib import Path
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = Path(__file__).resolve().parents[1]
PASS = "piin"
files = {
    "/tmp/index.html": REPO / "traumuhr/webpages/index.html",
    "/tmp/uhr.html": REPO / "traumuhr/webpages/uhr.html",
}
assert "sendBeacon" in files["/tmp/index.html"].read_text(encoding="utf-8")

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
for remote, local in files.items():
    with sftp.file(remote, "w") as f:
        f.write(local.read_text(encoding="utf-8").replace("\r\n", "\n"))
    print("put", remote)
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 /tmp/index.html "$REPO/traumuhr/webpages/index.html"
install -m 644 /tmp/uhr.html "$REPO/traumuhr/webpages/uhr.html"
cp -a /tmp/index.html /var/www/traumuhr/
cp -a /tmp/uhr.html /var/www/traumuhr/
rm -f /var/www/traumuhr/uebersetzer.html
grep -c sendBeacon /var/www/traumuhr/index.html
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(60)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
while True:
    chunk = chan.recv(8192)
    if not chunk:
        break
    sys.stdout.write(chunk.decode("utf-8", "replace"))
    sys.stdout.flush()
c.close()
