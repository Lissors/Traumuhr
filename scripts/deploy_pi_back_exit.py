#!/usr/bin/env python3
"""Deploy Pi ← via same-origin /traum/exit."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8")
cover = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8")
now = (ROOT / "multimedia" / "traum-now-server.py").read_text(encoding="utf-8")
nginx = (ROOT / "scripts" / "nginx-mympd-kiosk.conf").read_text(encoding="utf-8")
assert "v=38" in js
assert "/traum/exit" in cover
assert "exit_to_hub_menu" in now
assert "traum/exit" in nginx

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
    ("mympd-custom.js", js),
    ("traum-cover.js", cover),
    ("traum-now-server.py", now),
    ("nginx-mympd-kiosk.conf", nginx),
):
    with sftp.file(f"/tmp/{name}", "w") as f:
        f.write(text.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/traum-now-server.py "$MM/traum-now-server.py"
install -m 755 /tmp/traum-now-server.py /usr/local/bin/traum-now-server.py
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
cp -a /tmp/mympd-custom.js "$MM/mympd-custom.js"
# nginx: live conf mit traum/clear ersetzen / ergänzen
live=$(grep -rl 'location = /traum/clear' /etc/nginx 2>/dev/null | head -1 || true)
if [ -n "$live" ]; then
  install -m 644 /tmp/nginx-mympd-kiosk.conf "$live"
fi
nginx -t && systemctl reload nginx
systemctl restart mympd
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user restart traum-now.service
sleep 1
echo loader=$(curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1)
echo exit_api=$(curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8081/traum/exit)
echo exit_body=$(curl -s -X POST http://127.0.0.1:8099/exit)
echo has_exit=$(grep -c exit_to_hub_menu /usr/local/bin/traum-now-server.py)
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

# Multimedia wieder starten falls Exit es gekillt hat
restart = r"""
export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0
sleep 0.5
if ! pgrep -f 'multimedia/session.py' >/dev/null; then
  nohup /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh >/tmp/traum-mm-launch.log 2>&1 &
  sleep 4
fi
pgrep -af 'session.py|traum-chromium' | head -5
"""
_, o, e = c.exec_command(restart)
print(o.read().decode("utf-8", "replace"), flush=True)
c.close()
print("ok")
