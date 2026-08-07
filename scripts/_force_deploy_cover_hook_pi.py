#!/usr/bin/env python3
import os
import base64
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = "piin"

cover = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8").replace("\r\n", "\n")
js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8").replace("\r\n", "\n")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
with sftp.file("/tmp/traum-cover.js", "w") as f:
    f.write(cover)
with sftp.file("/tmp/mympd-custom.js", "w") as f:
    f.write(js)
sftp.close()

remote = r"""
set -e
pkill -9 -f traum-chromium-mm || true
pkill -9 -f 'chromium.*8081' || true
sleep 0.5
rm -rf /tmp/traum-chromium-mm
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
systemctl restart mympd
sleep 1
echo -n loader=; curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*' || echo MISSING
echo
echo -n hook=; curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=10' | grep -c 'setCurrentCover = function' || true
echo
ls -la "$MM/now/traum-cover.js" "$MM/traum-cover.js"
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(40)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    try:
        chunk = chan.recv(4096)
    except Exception:
        break
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"))
c.close()
