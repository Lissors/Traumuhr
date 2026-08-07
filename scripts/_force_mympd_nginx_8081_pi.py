#!/usr/bin/env python3
import os
import base64
import paramiko

PASS = "piin"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
REMOTE = r"""
set -euo pipefail
echo '=== find http_port ==='
find /var/lib /etc -name 'http_port' 2>/dev/null
find /var/lib/mympd -type f -exec grep -l '8081\|http_port' {} \; 2>/dev/null | head -20
echo '=== mympd config dump ==='
ls -la /var/lib/mympd/config/
echo -n 'http_port='; cat /var/lib/mympd/config/http_port; echo
echo -n 'http_host='; cat /var/lib/mympd/config/http_host; echo
# also state?
ls /var/lib/mympd/state 2>/dev/null | head
# stop mympd, set port, start nginx on 8081
systemctl stop mympd
sleep 1
printf '%s' '8082' > /var/lib/mympd/config/http_port
# private path if used
if [ -d /var/lib/private/mympd/config ]; then
  printf '%s' '8082' > /var/lib/private/mympd/config/http_port
fi
# ensure nginx site enabled
test -f /etc/nginx/sites-available/mympd-kiosk
ln -sfn /etc/nginx/sites-available/mympd-kiosk /etc/nginx/sites-enabled/mympd-kiosk
nginx -t
systemctl restart nginx
sleep 1
systemctl start mympd
sleep 2
echo '=== ports after ==='
ss -lntp | grep -E ':8081|:8082' || true
echo -n 'http_port file='; cat /var/lib/mympd/config/http_port; echo
curl -s -o /dev/null -w 'nginx8081=%{http_code}\n' http://127.0.0.1:8081/
curl -s -o /dev/null -w 'traum_now=%{http_code}\n' http://127.0.0.1:8081/traum/now.json
curl -s -o /dev/null -w 'traum_js=%{http_code}\n' http://127.0.0.1:8081/traum/traum-cover.js
curl -s -o /dev/null -w 'backend8082=%{http_code}\n' http://127.0.0.1:8082/
curl -sI http://127.0.0.1:8081/ | tr -d '\r' | grep -i content-security || echo 'no csp header'
# who owns 8081
ss -lntp | grep 8081
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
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
