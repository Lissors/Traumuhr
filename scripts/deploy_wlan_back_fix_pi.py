#!/usr/bin/env python3
import os
import base64
import sys
from pathlib import Path
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = Path(__file__).resolve().parents[1]
PASS = "piin"
files = {
    "/tmp/hub-wlan.html": REPO / "hub/webpages/wlan.html",
    "/tmp/hub-wifi_web.py": REPO / "hub/wifi_web.py",
    "/tmp/hub-menu.py": REPO / "hub/menu.py",
}
assert "/close" in files["/tmp/hub-wlan.html"].read_text(encoding="utf-8")
assert "traum-chromium-wlan" in files["/tmp/hub-wifi_web.py"].read_text(encoding="utf-8")
assert "local=1" in files["/tmp/hub-menu.py"].read_text(encoding="utf-8")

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
for remote, local in files.items():
    with sftp.file(remote, "w") as f:
        f.write(local.read_text(encoding="utf-8").replace("\r\n", "\n"))
    print("put", remote)
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/hub-wlan.html "$REPO/hub/webpages/wlan.html"
install -m 644 -o li -g li /tmp/hub-wifi_web.py "$REPO/hub/wifi_web.py"
install -m 644 -o li -g li /tmp/hub-menu.py "$REPO/hub/menu.py"
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traum-hub-wifi.service
sleep 1.2
curl -s http://127.0.0.1:8085/health
echo
curl -s http://127.0.0.1:8085/wlan?local=1 | grep -o "location.href = '/close'" | head -1
curl -s -o /dev/null -w 'close=%{http_code}\n' http://127.0.0.1:8085/close
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(40)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"))
c.close()
