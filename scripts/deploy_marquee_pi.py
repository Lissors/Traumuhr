#!/usr/bin/env python3
"""Deploy cover marquee (JS+CSS) to Pi."""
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
    }
    for p in files.values():
        assert p.is_file(), p
    js = files["/tmp/mympd-custom.js"].read_text(encoding="utf-8")
    assert "traum-cover.js?v=12" in js
    assert len(js.encode()) <= 7800, len(js.encode())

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
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
pkill -9 -f traum-chromium-mm || true
sleep 0.4
rm -rf /tmp/traum-chromium-mm || true
systemctl restart mympd
sleep 1
echo -n loader=; curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*'
echo
echo -n marquee_js=; curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=12' | grep -c traumMarquee
echo
echo -n marquee_css=; curl -s http://127.0.0.1:8081/custom.css | grep -c traumMarquee
echo
echo DONE
"""
    b64 = base64.b64encode(remote.encode()).decode()
    chan = c.get_transport().open_session()
    chan.get_pty()
    chan.settimeout(50)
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
