#!/usr/bin/env python3
import os
"""Find how myMPD exposes current song / footer title in frontend JS."""
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
# find bundled js
JS=$(ls /usr/share/mympd/htdocs/*.js 2>/dev/null | head -5)
ls /usr/share/mympd/htdocs/ 2>/dev/null | head -30
echo '---'
# search in installed assets
grep -Rno --include='*.js' -m 5 'footerTitle\|currentSong\|FooterTitle\|parseCurrentSong' /usr/share/mympd/htdocs 2>/dev/null | head -40
echo '---'
grep -Rno --include='*.js' -m 5 'footerTitle\|currentSong\|parseCurrentSong' /var/lib/mympd 2>/dev/null | head -20
echo '--- api ---'
curl -s -X POST http://127.0.0.1:8082/api/0 -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"MYMPD_API_PLAYER_CURRENT_SONG","params":{}}' | head -c 800
echo
""",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
