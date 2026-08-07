#!/usr/bin/env python3
"""Deploy Traumuhr myMPD custom_css / custom_js and clear kiosk SW cache."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    # myMPD drops custom.js if larger than ~8 KiB — keep LF and check after deploy
    css = (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8").replace(
        "\r\n", "\n"
    ).replace("\r", "\n")
    js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8").replace(
        "\r\n", "\n"
    ).replace("\r", "\n")
    if len(js.encode("utf-8")) > 7800:
        raise SystemExit(
            f"custom.js too large for myMPD ({len(js.encode('utf-8'))} > 7800 bytes)"
        )

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()
    with sftp.file("/tmp/mympd-custom.css", "w") as f:
        f.write(css)
    with sftp.file("/tmp/mympd-custom.js", "w") as f:
        f.write(js)
    sftp.close()

    script = r"""
set -e
install -d -o li -g li /var/lib/mympd/config
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
# Kiosk-Cache (altes leeres custom.css)
pkill -f traum-chromium-mm || true
rm -rf /tmp/traum-chromium-mm/Default/Service\ Worker* \
       /tmp/traum-chromium-mm/Default/Cache \
       /tmp/traum-chromium-mm/Default/Code\ Cache 2>/dev/null || true
systemctl reset-failed mympd || true
systemctl restart mympd
sleep 2
systemctl is-active mympd
echo -n 'css '; curl -s http://127.0.0.1:8081/custom.css | wc -c
echo -n 'js  '; curl -s http://127.0.0.1:8081/custom.js | wc -c
curl -s http://127.0.0.1:8081/custom.css | tr '\n' ' ' | grep -o -- '#traumRadioFilters' | head -1
curl -s http://127.0.0.1:8081/custom.js | tr '\n' ' ' | grep -o -- 'traumRadioFilters' | head -1
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    print(
        "DONE — Multimedia neu oeffnen / Hard-Reload "
        f"http://{HOST}:8081/",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
