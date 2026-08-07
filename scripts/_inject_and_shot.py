#!/usr/bin/env python3
"""Deploy style inject via cover.js, wipe chromium profile, restart session, screenshot."""
from __future__ import annotations
import os

import base64
import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

js_custom = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8")
css = (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8")
js_cover = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8")
assert "v=31" in js_custom
assert "hideMympdLogo" in js_cover
assert "traumFooterBleed" in js_cover
assert "100vw" in css

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
with sftp.file("/tmp/mympd-custom.js", "w") as f:
    f.write(js_custom.replace("\r\n", "\n"))
with sftp.file("/tmp/mympd-custom.css", "w") as f:
    f.write(css.replace("\r\n", "\n"))
with sftp.file("/tmp/traum-cover.js", "w") as f:
    f.write(js_cover.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
cp -a /tmp/mympd-custom.js "$MM/mympd-custom.js"
cp -a /tmp/mympd-custom.css "$MM/mympd-custom.css"
systemctl restart mympd
sleep 1.2
echo loader=$(curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1)
echo css=$(curl -s http://127.0.0.1:8081/custom.css | grep -c '100vw')
echo logo_rule=$(curl -s http://127.0.0.1:8081/custom.css | grep -c 'headerLeft')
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

# clean relaunch kiosk
restart = r"""
export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0
pkill -f '/multimedia/session.py' || true
pkill -f 'traum-chromium-mm' || true
pkill -f 'chromium.*8081' || true
sleep 0.8
rm -rf /tmp/traum-chromium-mm
nohup /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh >/tmp/traum-mm-launch.log 2>&1 &
sleep 5
pgrep -af 'session.py' | head -3
pgrep -af 'chromium.*8081' | head -2
grim /tmp/traum-screen.png
ls -la /tmp/traum-screen.png
"""
_, o, e = c.exec_command(restart)
print(o.read().decode("utf-8", "replace"), flush=True)
print(e.read().decode("utf-8", "replace")[:500], flush=True)
sftp = c.open_sftp()
sftp.get("/tmp/traum-screen.png", str(ROOT / "scripts" / "_traum-screen.png"))
sftp.close()
c.close()
print("screenshot ok", (ROOT / "scripts" / "_traum-screen.png").stat().st_size)
