#!/usr/bin/env python3
"""Ensure nginx accepts large alarm WAVs (100m body size)."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
ngx = (ROOT / "scripts" / "nginx-traumuhr-gateway.conf").read_text(encoding="utf-8")
assert "client_max_body_size 100m" in ngx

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
with sftp.file("/tmp/nginx-traumuhr-gateway.conf", "w") as f:
    f.write(ngx.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
ln -sfn /etc/nginx/sites-available/traumuhr-gateway /etc/nginx/sites-enabled/traumuhr-gateway

# global http{} too (manche Defaults überschreiben Location)
if ! grep -q 'client_max_body_size 100m' /etc/nginx/nginx.conf; then
  sed -i '/^http {/a\    client_max_body_size 100m;' /etc/nginx/nginx.conf
fi

nginx -t
systemctl reload nginx
echo '=== active limits ==='
nginx -T 2>/dev/null | grep client_max_body_size || true

dd if=/dev/zero of=/tmp/big-alarm.wav bs=1M count=30 status=none
code=$(curl -s -o /tmp/up-big.txt -w '%{http_code}' -m 120 \
  -F 'file=@/tmp/big-alarm.wav;filename=big-alarm-probe.wav' \
  'http://127.0.0.1/api/sd/upload?dir=/sounds/alarmsounds')
echo upload=$code
head -c 100 /tmp/up-big.txt; echo
ls -la /home/li/Traumuhr_Raspberry/assets/sounds/alarmsounds/big-alarm-probe.wav 2>&1 || true
rm -f /tmp/big-alarm.wav /home/li/Traumuhr_Raspberry/assets/sounds/alarmsounds/big-alarm-probe.wav
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(180)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
