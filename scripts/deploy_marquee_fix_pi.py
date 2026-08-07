#!/usr/bin/env python3
"""Deploy visible marquee: song.json file + now-server + CSS/JS."""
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
        "/tmp/traum-cover.js": ROOT / "multimedia" / "traum-cover.js",
        "/tmp/mympd-custom.js": ROOT / "multimedia" / "mympd-custom.js",
        "/tmp/mympd-custom.css": ROOT / "multimedia" / "mympd-custom.css",
        "/tmp/traum-now-server.py": ROOT / "multimedia" / "traum-now-server.py",
        "/tmp/marquee.css": ROOT / "multimedia" / "marquee.css",
    }
    assert "v=14" in files["/tmp/mympd-custom.js"].read_text(encoding="utf-8")
    css_len = len(files["/tmp/mympd-custom.css"].read_bytes())
    assert css_len <= 7800, css_len

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    for remote, local in files.items():
        with sftp.file(remote, "w") as f:
            f.write(local.read_text(encoding="utf-8").replace("\r\n", "\n"))
    sftp.close()

    remote = r"""
set -e
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
install -m 644 -o li -g li /tmp/marquee.css "$MM/marquee.css"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
ln -sfn "$MM/marquee.css" "$MM/now/marquee.css"
install -m 644 -o li -g li /tmp/traum-now-server.py "$MM/traum-now-server.py"
install -m 755 /tmp/traum-now-server.py /usr/local/bin/traum-now-server.py
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
# nginx: json + css under /traum/
CONF=/etc/nginx/sites-available/mympd-kiosk
if ! grep -q 'application/json' "$CONF"; then
  sed -i '/types {/a\            application/json json;' "$CONF" || true
fi
if ! grep -q 'text/css css' "$CONF"; then
  sed -i '/types {/a\            text/css css;' "$CONF" || true
fi
nginx -t && systemctl reload nginx || true
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traum-now.service
sleep 1.2
# Musik kurz an (falls Queue) damit song.json Inhalt hat — optional
mpc play >/dev/null 2>&1 || true
sleep 0.4
pkill -9 -f traum-chromium-mm || true
sleep 0.3
rm -rf /tmp/traum-chromium-mm || true
systemctl restart mympd
sleep 1
echo -n custom_css_len=; curl -s http://127.0.0.1:8081/custom.css | wc -c; echo
echo -n marquee_css=; curl -s -o /dev/null -w '%{http_code} %{content_type}\n' http://127.0.0.1:8081/traum/marquee.css
echo -n song=; curl -s http://127.0.0.1:8081/traum/song.json; echo
echo -n loader=; curl -s http://127.0.0.1:8081/custom.js | grep -o 'traum-cover.js?v=[0-9]*'; echo
echo DONE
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


if __name__ == "__main__":
    main()
