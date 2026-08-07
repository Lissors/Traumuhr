#!/usr/bin/env python3
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
_, o, _ = c.exec_command(
    r"""
WP=/home/li/Traumuhr_Raspberry/traumuhr/webpages
echo FILE_uhr=$(grep -E 'Hauptmenü|>Live</a>' "$WP/uhr.html" | head -5)
echo FILE_live=$(grep -E '<h2>|href="/uhr"' "$WP/live.html" | head -5)
echo FILE_video=$(grep -c panelPower "$WP/video.html" || true)
echo FILE_sounds=$(grep -E 'Tick rechts|href="/uhr"' "$WP/sounds.html" | head -5)
echo FILE_zeit=$(grep 'Zurück' "$WP/zeit.html" | head -2)
echo FILE_sd=$(grep 'Zurück' "$WP/sd.html" | head -2)
echo PORTS=
ss -lntp 2>/dev/null | grep -E '8080|443' | head -10
for u in http://127.0.0.1:8080/uhr http://127.0.0.1/uhr https://127.0.0.1/uhr; do
  code=$(curl -sk -o /tmp/t.html -w '%{http_code}' -m 3 "$u" || echo fail)
  echo "GET $u -> $code bytes=$(wc -c </tmp/t.html 2>/dev/null || echo 0)"
  grep -oE 'Hauptmenü|>Live</|panelPower|href="/uhr">Zurück' /tmp/t.html 2>/dev/null | head -8
done
"""
)
print(o.read().decode("utf-8", "replace"))
c.close()
