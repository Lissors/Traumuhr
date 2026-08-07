#!/usr/bin/env python3
"""Repair truncated myMPD navbar_icons JSON (fixes JS views error)."""
from __future__ import annotations

import base64
import json
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

# Official default + Radio → Favorites (valid view path)
NAV = [
    {"ligature": "home", "title": "Home", "options": ["Home"]},
    {"ligature": "play_arrow", "title": "Playback", "options": ["Playback"]},
    {"ligature": "queue_music", "title": "Queue", "options": ["Queue"]},
    {"ligature": "library_music", "title": "Browse", "options": ["Browse"]},
    {
        "ligature": "radio",
        "title": "Radio",
        "options": ["Browse", "Radio", "Favorites"],
    },
    {"ligature": "search", "title": "Search", "options": ["Search"]},
]


def main() -> int:
    nav_json = json.dumps(NAV, ensure_ascii=False, indent=2) + "\n"
    # validate locally
    json.loads(nav_json)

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
    with sftp.file("/home/li/navbar_icons_ok.json", "w") as f:
        f.write(nav_json)
    sftp.close()

    cmd = r"""
set -e
NAV=/home/li/navbar_icons_ok.json
python3 -c "import json; json.load(open('/home/li/navbar_icons_ok.json')); print('json_ok')"
for d in /var/lib/mympd/state /var/lib/private/mympd/state; do
  if [ -d "$d" ]; then
    cp "$NAV" "$d/navbar_icons"
    chown nobody:nogroup "$d/navbar_icons" 2>/dev/null || true
    chmod 644 "$d/navbar_icons"
    echo "wrote $d/navbar_icons bytes=$(wc -c < "$d/navbar_icons")"
    python3 -c "import json; json.load(open('$d/navbar_icons')); print('valid')"
  fi
done
systemctl restart mympd
sleep 2
systemctl is-active mympd
# settings must include UI bits
curl -s http://127.0.0.1:8081/api/default \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"MYMPD_API_SETTINGS_GET","params":{}}' \
  | python3 -c "
import sys,json
d=json.load(sys.stdin)
r=d.get('result') or d.get('error') or {}
print('keys', sorted(list(r.keys()))[:40] if isinstance(r,dict) else r)
print('has_navbar', 'navbarIcons' in r or 'navbar' in str(r)[:200])
print('error', d.get('error'))
# show view-related
for k in r:
  if 'view' in k.lower() or 'nav' in k.lower() or 'ui' in k.lower():
    v=r[k]
    print(k, type(v).__name__, str(v)[:120])
"
"""
    b64 = base64.b64encode(cmd.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    print(
        "DONE — Browser-Cache leeren / Hard-Reload: http://%s:8081/" % HOST,
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
