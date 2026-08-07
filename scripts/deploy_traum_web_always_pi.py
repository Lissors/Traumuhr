#!/usr/bin/env python3
"""Always-on Traumuhr web :8080 so /sd upload works without display app."""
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
    "run_web.py": (ROOT / "traumuhr" / "run_web.py").read_text(encoding="utf-8"),
    "app.py": (ROOT / "traumuhr" / "app.py").read_text(encoding="utf-8"),
    "hub_launcher.py": (ROOT / "hub" / "hub_launcher.py").read_text(encoding="utf-8"),
    "pi_kiosk.sh": (ROOT / "hub" / "pi_kiosk.sh").read_text(encoding="utf-8"),
}
assert "traum-web" in files["run_web.py"]
assert "web_owned" in files["app.py"]
assert "run_web.py" in files["pi_kiosk.sh"]
assert r"traumuhr($| )" in files["hub_launcher.py"]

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
with sftp.file("/tmp/run_web.py", "w") as f:
    f.write(files["run_web.py"].replace("\r\n", "\n"))
with sftp.file("/tmp/traum_app.py", "w") as f:
    f.write(files["app.py"].replace("\r\n", "\n"))
with sftp.file("/tmp/hub_launcher.py", "w") as f:
    f.write(files["hub_launcher.py"].replace("\r\n", "\n"))
with sftp.file("/tmp/pi_kiosk.sh", "w") as f:
    f.write(files["pi_kiosk.sh"].replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/run_web.py "$REPO/traumuhr/run_web.py"
install -m 644 -o li -g li /tmp/traum_app.py "$REPO/traumuhr/app.py"
install -m 644 -o li -g li /tmp/hub_launcher.py "$REPO/hub/hub_launcher.py"
install -m 755 -o li -g li /tmp/pi_kiosk.sh "$REPO/hub/pi_kiosk.sh"

# Display-Traumuhr beenden (Port freigeben), always-on Web starten
pkill -f '[-]m traumuhr($| )' || true
sleep 0.6
# alten Port-Inhaber killen falls noch da
PID=$(ss -lptn 2>/dev/null | sed -n 's/.*:8080 .*pid=\([0-9]*\).*/\1/p' | head -1 || true)
if [ -n "${PID:-}" ]; then
  # nur killen wenn nicht schon run_web
  if ! tr '\0' ' ' < /proc/$PID/cmdline 2>/dev/null | grep -q run_web; then
    kill "$PID" 2>/dev/null || true
    sleep 0.4
  fi
fi

if ! pgrep -f 'traumuhr/run_web.py' >/dev/null 2>&1; then
  sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 PYTHONPATH="$REPO" \
    bash -lc "nohup /usr/bin/python3 '$REPO/traumuhr/run_web.py' >/tmp/traum-web.log 2>&1 &"
  sleep 1
fi

# Hub-Launcher Pattern neu laden
pkill -f 'hub/hub_launcher.py' || true
sleep 0.3
HUB_PY="$REPO/hub/.venv/bin/python3"
[ -x "$HUB_PY" ] || HUB_PY=/usr/bin/python3
sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 \
  bash -lc "nohup '$HUB_PY' '$REPO/hub/hub_launcher.py' >/tmp/hub-launcher.log 2>&1 &"
sleep 0.6

echo web=$(pgrep -af 'traumuhr/run_web.py' | head -1 || echo NONE)
echo port=$(ss -lptn 2>/dev/null | grep 8080 || echo NONE)
echo upload=$(curl -s -o /tmp/up.txt -w '%{http_code}' -F 'file=@/etc/hostname;filename=upload-probe.txt' \
  'http://127.0.0.1/api/sd/upload?dir=/sounds')
echo body=$(cat /tmp/up.txt 2>/dev/null || true)
ls -la "$REPO/assets/sounds/upload-probe.txt" 2>&1 || true
rm -f "$REPO/assets/sounds/upload-probe.txt"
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
c.close()
