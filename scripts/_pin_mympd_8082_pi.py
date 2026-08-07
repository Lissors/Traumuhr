#!/usr/bin/env python3
import os
import base64
import paramiko

PASS = "piin"
REMOTE = r"""
set -euo pipefail
echo '=== unit ==='
systemctl cat mympd | head -80
echo '=== status ==='
systemctl status mympd --no-pager -l | head -30 || true
journalctl -u mympd -n 30 --no-pager || true

# pin port via systemd drop-in + config
mkdir -p /etc/systemd/system/mympd.service.d
cat > /etc/systemd/system/mympd.service.d/port.conf <<'EOF'
[Service]
# Keep API on 8082; nginx owns public :8081
ExecStartPre=/bin/bash -c 'printf 8082 > /var/lib/mympd/config/http_port'
EOF

systemctl stop mympd || true
sleep 1
# free 8081 for nginx if mympd grabbed it
fuser -k 8081/tcp 2>/dev/null || true
sleep 0.5
printf '8082' > /var/lib/mympd/config/http_port
chown li:li /var/lib/mympd/config/http_port

systemctl daemon-reload
systemctl restart nginx
systemctl start mympd
sleep 2

echo -n 'http_port='; cat /var/lib/mympd/config/http_port; echo
ss -lntp | grep -E ':8081|:8082' || true
curl -s -o /dev/null -w 'ui=%{http_code}\n' http://127.0.0.1:8081/
curl -s -o /dev/null -w 'api_proxy_custom=%{http_code}\n' http://127.0.0.1:8081/custom.js
curl -s -o /dev/null -w 'backend=%{http_code}\n' http://127.0.0.1:8082/
curl -s -o /dev/null -w 'traum=%{http_code}\n' http://127.0.0.1:8081/traum/now.json
curl -sI http://127.0.0.1:8081/ | tr -d '\r' | grep -i content-security
curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*' || true
curl -s http://127.0.0.1:8081/traum/now.json; echo
pkill -f traum-chromium-mm || true
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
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
print(out.decode("utf-8", "replace"))
c.close()
