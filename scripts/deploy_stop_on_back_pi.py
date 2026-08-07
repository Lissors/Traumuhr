#!/usr/bin/env python3
"""Deploy: Zurück → MPD stop + Spotify clear (inkl. /usr/local/bin traum-now)."""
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
    "mympd-custom.css": (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8"),
    "traum-cover.js": (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8"),
    "traum-now-server.py": (ROOT / "multimedia" / "traum-now-server.py").read_text(encoding="utf-8"),
    "hub_launcher.py": (ROOT / "hub" / "hub_launcher.py").read_text(encoding="utf-8"),
}
assert "v=35" in files["mympd-custom.js"]
assert "stopAllPlayback" in files["traum-cover.js"]
assert "stop_all_audio" in files["traum-now-server.py"]
assert "stop_multimedia_audio" in files["hub_launcher.py"]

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
# launcher binary/path falls vorhanden
if [ -f /usr/local/bin/traum-hub-launcher.py ]; then
  install -m 755 /tmp/hub_launcher.py /usr/local/bin/traum-hub-launcher.py
fi
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
cp -a /tmp/mympd-custom.js "$MM/mympd-custom.js"
cp -a /tmp/mympd-custom.css "$MM/mympd-custom.css"
systemctl restart mympd
# traum-now als User-Service
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user restart traum-now.service
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user restart traum-hub-launcher.service || true
sleep 1.2
echo loader=$(curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1)
echo stopfn=$(curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=35' | grep -c stopAllPlayback)
echo clear8099=$(curl -s -X POST http://127.0.0.1:8099/clear)
echo clear8081=$(curl -s -X POST http://127.0.0.1:8081/traum/clear)
# verify mpc stop is in installed file
echo has_stop=$(grep -c stop_all_audio /usr/local/bin/traum-now-server.py)
pgrep -af 'traum-now-server|hub_launcher' | head -8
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
