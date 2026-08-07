#!/usr/bin/env python3
"""Deploy cover.js that clears USB art when switching to radio streams."""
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
    cover = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8").replace("\r\n", "\n")
    js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8").replace("\r\n", "\n")
    if len(js.encode()) > 7800:
        raise SystemExit(f"custom.js too large: {len(js.encode())}")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    with sftp.file("/tmp/traum-cover.js", "w") as f:
        f.write(cover)
    with sftp.file("/tmp/mympd-custom.js", "w") as f:
        f.write(js)
    sftp.close()

    remote = r"""
set -e
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
pkill -f traum-chromium-mm || true
rm -rf /tmp/traum-chromium-mm/Default/Service\ Worker* \
       /tmp/traum-chromium-mm/Default/Cache \
       /tmp/traum-chromium-mm/Default/Code\ Cache 2>/dev/null || true
systemctl restart mympd
sleep 1
echo -n 'loader='; curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*'
echo
echo -n 'cover_has_hardClear='; curl -s http://127.0.0.1:8081/traum/traum-cover.js | grep -c hardClearMpdCovers
echo
curl -s -o /dev/null -w 'coverjs=%{http_code} size=%{size_download}\n' http://127.0.0.1:8081/traum/traum-cover.js
"""
    b64 = base64.b64encode(remote.encode()).decode()
    chan = c.get_transport().open_session()
    chan.get_pty()
    chan.settimeout(40)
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
        "DONE — Multimedia neu oeffnen. USB→Radio: altes Cover wird entfernt; "
        "Radio→USB: neues Cover gesetzt.",
        flush=True,
    )


if __name__ == "__main__":
    main()
