#!/usr/bin/env python3
import os
import base64
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8").replace("\r\n", "\n")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
with sftp.file("/tmp/mympd-custom.js", "w") as f:
    f.write(js)
sftp.close()
remote = r"""
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
pkill -f traum-chromium-mm || true
systemctl restart mympd
sleep 1
curl -s http://127.0.0.1:8081/custom.js | grep -o 'traum-cover.js?v=[0-9]*'
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(40)
chan.exec_command(f"echo 'piin' | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
print(chan.recv(8000).decode("utf-8", "replace"))
c.close()
