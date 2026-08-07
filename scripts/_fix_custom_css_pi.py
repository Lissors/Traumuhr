#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
echo '=== config files ==='
ls -la /var/lib/mympd/config/ | head -40
echo '=== custom_css head ==='
wc -c /var/lib/mympd/config/custom_css /var/lib/mympd/config/custom.css 2>/dev/null
grep -c traumMarquee /var/lib/mympd/config/custom_css /var/lib/mympd/config/custom.css 2>/dev/null
echo '=== http custom.css ==='
curl -sI http://127.0.0.1:8081/custom.css | head -15
curl -s http://127.0.0.1:8081/custom.css | wc -c
curl -s http://127.0.0.1:8082/custom.css | wc -c
echo '---8082 first 200---'
curl -s http://127.0.0.1:8082/custom.css | head -c 300; echo
echo '---grep http---'
curl -s http://127.0.0.1:8082/custom.css | grep -c traumMarquee || true
# mympd might use /assets or state
find /var/lib/mympd -name '*custom*' 2>/dev/null
grep -r traumMarquee /var/lib/mympd/config/ 2>/dev/null | head
echo '=== mpc ==='
mpc status | head -3
mpc current
""",
    timeout=25,
)
print(o.read().decode("utf-8", "replace"))
c.close()
