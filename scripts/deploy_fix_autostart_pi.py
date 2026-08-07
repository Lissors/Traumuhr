#!/usr/bin/env python3
"""Fix: /traum/clear darf MPD nicht stoppen; Stop nur über /traum/stop."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

files = {
    "mympd-custom.js": (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8"),
    "traum-cover.js": (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8"),
    "traum-now-server.py": (ROOT / "multimedia" / "traum-now-server.py").read_text(encoding="utf-8"),
    "hub_launcher.py": (ROOT / "hub" / "hub_launcher.py").read_text(encoding="utf-8"),
    "nginx-mympd-kiosk.conf": (ROOT / "scripts" / "nginx-mympd-kiosk.conf").read_text(encoding="utf-8"),
}
assert "v=37" in files["mympd-custom.js"]
assert "/traum/stop" in files["traum-cover.js"]
assert 'path in ("/clear"' in files["traum-now-server.py"]
assert "/traum/stop" in files["nginx-mympd-kiosk.conf"]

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
for name, text in files.items():
    with sftp.file(f"/tmp/{name}", "w") as f:
        f.write(text.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
HUB=/home/li/Traumuhr_Raspberry/hub
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/traum-now-server.py "$MM/traum-now-server.py"
install -m 755 /tmp/traum-now-server.py /usr/local/bin/traum-now-server.py
install -m 644 -o li -g li /tmp/hub_launcher.py "$HUB/hub_launcher.py"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
cp -a /tmp/mympd-custom.js "$MM/mympd-custom.js"
# nginx stop location
if [ -f /etc/nginx/sites-enabled/mympd-kiosk ] || [ -f /etc/nginx/sites-available/mympd-kiosk ]; then
  conf=$(readlink -f /etc/nginx/sites-enabled/mympd-kiosk 2>/dev/null || echo /etc/nginx/sites-available/mympd-kiosk)
  if [ -f "$conf" ]; then
    install -m 644 /tmp/nginx-mympd-kiosk.conf "$conf"
  fi
fi
# also common path used by project
if [ -f /etc/nginx/conf.d/mympd-kiosk.conf ]; then
  install -m 644 /tmp/nginx-mympd-kiosk.conf /etc/nginx/conf.d/mympd-kiosk.conf
fi
# find live conf with traum/clear
live=$(grep -rl 'traum/clear' /etc/nginx 2>/dev/null | head -1 || true)
if [ -n "$live" ]; then
  if ! grep -q 'traum/stop' "$live"; then
    # inject stop location after clear block if missing
    cp -a "$live" "${live}.bak-stop"
    install -m 644 /tmp/nginx-mympd-kiosk.conf "$live"
  fi
fi
nginx -t && systemctl reload nginx
systemctl restart mympd
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user restart traum-now.service
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user restart traum-hub-launcher.service || true
sleep 1.2
echo loader=$(curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1)
echo clear=$(curl -s -X POST http://127.0.0.1:8081/traum/clear)
echo stop=$(curl -s -X POST http://127.0.0.1:8081/traum/stop)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(90)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
