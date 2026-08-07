#!/usr/bin/env python3
"""Deploy: Zurück als Icon unten in myMPD-Fav-Leiste (+ session ohne Tk-Chip)."""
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
session = (ROOT / "multimedia" / "session.py").read_text(encoding="utf-8")
assert "v=32" in js_custom
assert "traumNavBack" in js_cover and "goHubMenu" in js_cover
assert "traumNavBack" in css
assert "withdraw" in session
assert len(js_custom.encode("utf-8")) < 7800, len(js_custom.encode("utf-8"))
assert len(css.encode("utf-8")) < 7800, len(css.encode("utf-8"))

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
for name, text in (
    ("mympd-custom.js", js_custom),
    ("mympd-custom.css", css),
    ("traum-cover.js", js_cover),
    ("session.py", session),
):
    with sftp.file(f"/tmp/{name}", "w") as f:
        f.write(text.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/session.py "$MM/session.py"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
cp -a /tmp/mympd-custom.js "$MM/mympd-custom.js"
cp -a /tmp/mympd-custom.css "$MM/mympd-custom.css"
systemctl restart mympd
sleep 1.2
echo loader=$(curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1)
echo nav=$(curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=32' | grep -c traumNavBack)
echo css_nav=$(curl -s http://127.0.0.1:8081/custom.css | grep -c traumNavBack)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(60)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)

restart = r"""
export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0
pkill -f '/multimedia/session.py' || true
pkill -f 'traum-chromium-mm' || true
pkill -f 'chromium.*8081' || true
sleep 0.8
rm -rf /tmp/traum-chromium-mm
nohup /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh >/tmp/traum-mm-launch.log 2>&1 &
sleep 5
pgrep -af 'session.py' | head -2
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
