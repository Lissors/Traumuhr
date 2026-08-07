#!/usr/bin/env python3
"""Fix 502: Traumuhr HTML static via nginx; hub relaunch if :8080 dead."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
WP = ROOT / "traumuhr" / "webpages"
pages = ("uhr.html", "zeit.html", "live.html", "video.html", "sounds.html", "sd.html", "index.html")
ngx = (ROOT / "scripts" / "nginx-traumuhr-gateway.conf").read_text(encoding="utf-8")
hub = (ROOT / "hub" / "hub_launcher.py").read_text(encoding="utf-8")
assert "try_files /uhr.html =404" in ngx
assert "stale_relaunch" in hub
assert "waitTraumApi" in (WP / "index.html").read_text(encoding="utf-8")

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
for n in pages:
    with sftp.file(f"/tmp/{n}", "w") as f:
        f.write((WP / n).read_text(encoding="utf-8").replace("\r\n", "\n"))
with sftp.file("/tmp/nginx-traumuhr-gateway.conf", "w") as f:
    f.write(ngx.replace("\r\n", "\n"))
with sftp.file("/tmp/hub_launcher.py", "w") as f:
    f.write(hub.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
WWW=/var/www/traumuhr
for f in uhr.html zeit.html live.html video.html sounds.html sd.html index.html; do
  install -m 644 -o li -g li "/tmp/$f" "$REPO/traumuhr/webpages/$f"
  install -m 644 "/tmp/$f" "$WWW/$f"
done
install -m 644 -o li -g li /tmp/hub_launcher.py "$REPO/hub/hub_launcher.py"
install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
ln -sfn /etc/nginx/sites-available/traumuhr-gateway /etc/nginx/sites-enabled/traumuhr-gateway
nginx -t
systemctl reload nginx

# Hub-Launcher als User li neu
sudo -u li pkill -f 'hub/hub_launcher.py' || true
sleep 0.4
HUB_PY="$REPO/hub/.venv/bin/python3"
[ -x "$HUB_PY" ] || HUB_PY=/usr/bin/python3
sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0 \
  bash -lc "nohup '$HUB_PY' '$REPO/hub/hub_launcher.py' >/tmp/hub-launcher.log 2>&1 &"
sleep 0.8

# Beweis: /uhr muss OHNE :8080 mit 200 kommen
WAS_UP=0
ss -lptn 2>/dev/null | grep -q ':8080' && WAS_UP=1 || true
if [ "$WAS_UP" = "1" ]; then
  PID=$(ss -lptn 2>/dev/null | sed -n 's/.*:8080 .*pid=\([0-9]*\).*/\1/p' | head -1)
  [ -n "${PID:-}" ] && kill "$PID" 2>/dev/null || true
  sleep 0.5
fi
echo uhr_no_backend=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/uhr)
echo uhr_body=$(curl -s http://127.0.0.1/uhr | grep -oE '<h1>[^<]*</h1>|Traumuhr' | head -2 | tr '\n' '|')
echo sd_static=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/sd)
# Traumuhr wieder starten
sudo -u li bash -lc 'printf "traumuhr\n" > /run/user/1000/traum-launch-target'
curl -s -m 3 -X POST http://127.0.0.1:8083/goto -H 'Content-Type: application/json' -d '{"app":"traumuhr"}' || true
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
  ss -lptn 2>/dev/null | grep -q ':8080' && break
  sleep 0.6
done
echo api=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/status || echo fail)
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
