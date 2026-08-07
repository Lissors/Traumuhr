#!/usr/bin/env python3
"""Deploy Spotify dismiss button + /traum/clear endpoint."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    files = {
        "/tmp/traum-now-server.py": (ROOT / "multimedia" / "traum-now-server.py").read_text(encoding="utf-8"),
        "/tmp/traum-cover.js": (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8"),
        "/tmp/mympd-custom.js": (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8"),
        "/tmp/mympd-custom.css": (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8"),
        "/tmp/mympd-kiosk.conf": (ROOT / "scripts" / "nginx-mympd-kiosk.conf").read_text(encoding="utf-8"),
    }
    for p in files:
        files[p] = files[p].replace("\r\n", "\n")
    if len(files["/tmp/mympd-custom.js"].encode()) > 7800:
        raise SystemExit("custom.js too large")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    for remote, text in files.items():
        with sftp.file(remote, "w") as f:
            f.write(text)
    sftp.close()

    remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 755 -o li -g li /tmp/traum-now-server.py "$MM/traum-now-server.py"
install -m 755 /tmp/traum-now-server.py /usr/local/bin/traum-now-server.py
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
install -m 644 /tmp/mympd-kiosk.conf /etc/nginx/sites-available/mympd-kiosk
ln -sfn /etc/nginx/sites-available/mympd-kiosk /etc/nginx/sites-enabled/mympd-kiosk

# user service for now-server
UNIT=/home/li/.config/systemd/user/traum-now.service
mkdir -p /home/li/.config/systemd/user
cat > "$UNIT" <<'EOF'
[Unit]
Description=Traumuhr now-playing + clear endpoint (:8099)
After=network.target

[Service]
Type=simple
Restart=always
RestartSec=2
Environment=TRAUM_NOW_ROOT=/home/li/Traumuhr_Raspberry/multimedia/now
Environment=TRAUM_NOW_PORT=8099
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
ExecStart=/usr/bin/python3 /usr/local/bin/traum-now-server.py

[Install]
WantedBy=default.target
EOF
chown -R li:li /home/li/.config/systemd "$MM"

nginx -t
systemctl reload nginx
systemctl restart mympd
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user enable --now traum-now.service
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traum-now.service
sleep 1
pkill -f traum-chromium-mm || true

echo -n 'now_svc='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active traum-now.service; echo
curl -s -o /dev/null -w 'clear=%{http_code}\n' http://127.0.0.1:8081/traum/clear
curl -s http://127.0.0.1:8081/traum/now.json; echo
curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*'
curl -s http://127.0.0.1:8081/custom.css | grep -c traumSpotClear
"""
    b64 = base64.b64encode(remote.encode()).decode()
    chan = c.get_transport().open_session()
    chan.get_pty()
    chan.settimeout(60)
    chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
    out = b""
    while True:
        try:
            chunk = chan.recv(4096)
        except Exception:
            break
        if not chunk:
            break
        out += chunk
    print(out.decode("utf-8", "replace"), flush=True)
    c.close()
    print(
        "DONE — Multimedia neu oeffnen. Bei Spotify erscheint unten rechts „Spotify aus“ "
        "(blendet Cover aus und trennt Connect).",
        flush=True,
    )


if __name__ == "__main__":
    main()
