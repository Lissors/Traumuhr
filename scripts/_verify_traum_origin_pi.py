#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    r"""
ss -lntp | grep -E ':8081|:8082' || true
echo -n port_file=; cat /var/lib/mympd/config/http_port; echo
systemctl is-active mympd nginx
curl -s -o /dev/null -w 'ui=%{http_code}\n' http://127.0.0.1:8081/
curl -s -o /dev/null -w 'custom=%{http_code}\n' http://127.0.0.1:8081/custom.js
curl -s -o /dev/null -w 'traum=%{http_code}\n' http://127.0.0.1:8081/traum/now.json
curl -s -o /dev/null -w 'coverjs=%{http_code}\n' http://127.0.0.1:8081/traum/traum-cover.js
curl -s -o /dev/null -w 'jpg=%{http_code}\n' http://127.0.0.1:8081/traum/cover.jpg
curl -s -o /dev/null -w 'backend=%{http_code}\n' http://127.0.0.1:8082/
curl -sI http://127.0.0.1:8081/ | tr -d '\r' | grep -i content-security || echo NO_CSP
curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*' || echo NO_LOADER
curl -s http://127.0.0.1:8081/traum/now.json; echo
ls -la /etc/systemd/system/mympd.service.d/ 2>/dev/null || true
""",
    timeout=25,
)
print(o.read().decode("utf-8", "replace"))
c.close()
