#!/usr/bin/env python3
"""Deploy: nginx Gateway nur HTTP :80 (kein TLS/443); traum-cover.js zurück per HTTP."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = Path(__file__).resolve().parents[1]
PASS = "piin"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
REMOTE = "/home/li/Traumuhr_Raspberry"
MM = f"{REMOTE}/multimedia"

ngx = (REPO / "scripts" / "nginx-traumuhr-gateway.conf").read_text(encoding="utf-8")
assert "listen 443" not in ngx
assert "ssl_certificate" not in ngx
assert "listen 80" in ngx
cover = (REPO / "multimedia" / "traum-cover.js").read_text(encoding="utf-8")
assert 'var portal = "http://" + host' in cover
assert 'var portal = "https://" + host' not in cover
wlan = (REPO / "hub" / "webpages" / "wlan.html").read_text(encoding="utf-8")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(
    HOST,
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
uploads = {
    "/tmp/nginx-traumuhr-gateway.conf": ngx,
    "/tmp/traum-cover.js": cover,
    f"{REMOTE}/multimedia/traum-cover.js": cover,
    f"{REMOTE}/scripts/nginx-traumuhr-gateway.conf": ngx,
    f"{REMOTE}/hub/webpages/wlan.html": wlan,
}
for remote, text in uploads.items():
    data = text.replace("\r\n", "\n")
    with sftp.file(remote, "w") as f:
        f.write(data)
    print("put", remote, flush=True)
sftp.close()

remote = r"""
set -euo pipefail
install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
ln -sfn /etc/nginx/sites-available/traumuhr-gateway /etc/nginx/sites-enabled/traumuhr-gateway
# Dead certs may remain; nginx must not reference them
grep -E 'listen 443|ssl_certificate' /etc/nginx/sites-enabled/traumuhr-gateway && exit 2 || true
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js" 2>/dev/null || true
nginx -t
systemctl reload nginx
sleep 0.5
echo '=== verify ==='
echo -n 'http_root='; curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1/; echo
echo -n 'http_lan='; curl -sS -o /dev/null -w '%{http_code}' http://<pi-host>/; echo
echo -n 'hub_boot='; curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1/hub-boot/status; echo
echo -n 'media_redir='; curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' http://127.0.0.1/media/; echo
echo -n 'mympd8081='; curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8081/; echo
echo -n 'cover_http='; curl -sS 'http://127.0.0.1:8081/traum/traum-cover.js' | grep -c 'Portal nur HTTP' || true; echo
echo '=== listeners 80/443 ==='
ss -lntp | grep -E ':80 |:443 ' || true
echo -n 'https_443='; curl -sk --connect-timeout 2 -o /dev/null -w '%{http_code}' https://127.0.0.1/ || echo closed; echo
echo DONE
""".replace("$MM", MM)

b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(120)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(8192)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
code = chan.recv_exit_status()
c.close()
raise SystemExit(code if code is not None else 1)
