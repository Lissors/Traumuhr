#!/usr/bin/env python3
"""Deploy: Handy — lokales Hören sichtbar (keine linke Nav unter 560px)."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

js_custom = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8")
css = (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8")
js_cover = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8")
assert "v=32" in js_custom
assert "forcePiLayout" not in js_custom
assert "localPlaybackBtn" in css
assert "#headerLeft" in css or "headerLeft" in css
assert "100vw" in css
assert "traumNavBack" in css
assert "volumeMenu" not in js_cover  # Lautstärke wieder native dropup
assert "traumNavBack" in js_cover
assert "goHubMenu" in js_cover
assert "traumHubBack" in js_cover  # still removes old floating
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
echo -n loader=; curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1; echo
echo -n css_len=; curl -s http://127.0.0.1:8081/custom.css | wc -c; echo
echo -n no_logo=; curl -s http://127.0.0.1:8081/custom.css | grep -c 'headerLeft'; echo
echo -n footer_vw=; curl -s http://127.0.0.1:8081/custom.css | grep -c '100vw'; echo
echo -n landscape=; curl -s http://127.0.0.1:8081/custom.css | grep -c 'orientation:landscape'; echo
echo -n no_vol_hack=; curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=29' | grep -c volumeMenu; echo
echo -n pi_kiosk=; curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=29' | grep -c isPiKiosk; echo
echo -n chrome_css=; curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=29' | grep -c traumChromeCss; echo
# Chromium neu laden (Kiosk), dann Screenshot
pkill -f 'traum-chromium-mm' || true
sleep 0.8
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
# session.py startet Chromium neu; kurz warten + Screenshot
import time
time.sleep(3.5)
sftp = c.open_sftp()
_, o, _ = c.exec_command(
    "export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0; "
    "rm -f /tmp/traum-screen.png; grim /tmp/traum-screen.png; ls -la /tmp/traum-screen.png"
)
print(o.read().decode("utf-8", "replace"), flush=True)
try:
    sftp.get(
        "/tmp/traum-screen.png",
        str(ROOT / "scripts" / "_traum-screen.png"),
    )
    print("screenshot ok")
except Exception as ex:
    print("shot", ex)
sftp.close()
c.close()
