#!/usr/bin/env python3
"""Upload full custom.js with LF endings and check serve length."""
from __future__ import annotations
import os

import base64
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"

js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8")
js = js.replace("\r\n", "\n").replace("\r", "\n")
css = (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8")
css = css.replace("\r\n", "\n").replace("\r", "\n")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
with sftp.file("/tmp/mympd-custom.js", "w") as f:
    f.write(js)
with sftp.file("/tmp/mympd-custom.css", "w") as f:
    f.write(css)
sftp.close()

REMOTE = r"""
set -e
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
wc -c /var/lib/mympd/config/custom.js
file /var/lib/mympd/config/custom.js
systemctl restart mympd
sleep 2
echo -n 'served_js '; curl -s http://127.0.0.1:8081/custom.js | wc -c
echo -n 'served_css '; curl -s http://127.0.0.1:8081/custom.css | wc -c
# if empty, try half file
if [ "$(curl -s http://127.0.0.1:8081/custom.js | wc -c)" = "0" ]; then
  head -c 4000 /tmp/mympd-custom.js > /tmp/half.js
  install -m 644 -o li -g li /tmp/half.js /var/lib/mympd/config/custom.js
  install -m 644 -o li -g li /tmp/half.js /var/lib/mympd/config/custom_js
  systemctl restart mympd
  sleep 2
  echo -n 'half_js '; curl -s http://127.0.0.1:8081/custom.js | wc -c
fi
"""
b64 = base64.b64encode(REMOTE.encode()).decode()
_, o, _ = c.exec_command(
    f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
    timeout=90,
    get_pty=True,
)
print(o.read().decode("utf-8", "replace"), flush=True)
c.close()
print("local_js_len", len(js.encode()))
