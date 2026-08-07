#!/usr/bin/env python3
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
    css = (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert len(css.encode()) <= 7800, len(css.encode())
    assert "--traum-bg-size: 42%" in css

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    with sftp.file("/tmp/mympd-custom.css", "w") as f:
        f.write(css)
    sftp.close()

    remote = r"""
set -e
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
systemctl restart mympd
sleep 0.8
echo -n len=; curl -s http://127.0.0.1:8081/custom.css | wc -c; echo
echo -n sizes=; curl -s http://127.0.0.1:8081/custom.css | grep -o '--traum-bg-size: [0-9]*%' | sort -u
echo
echo DONE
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


if __name__ == "__main__":
    main()
