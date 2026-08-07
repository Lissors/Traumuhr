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
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
echo '=== now.json ==='
cat /home/li/Traumuhr_Raspberry/multimedia/now/now.json; echo
echo '=== mpd ==='
mpc status | head -4
mpc -f '%file%|%title%|%artist%' current
echo '=== albumart sample ==='
FILE=$(mpc -f '%file%' current)
echo "file=$FILE"
if [ -n "$FILE" ]; then
  ENC=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1], safe=''))" "$FILE")
  curl -s -o /dev/null -w "albumart8081=%{http_code} size=%{size_download}\n" \
    "http://127.0.0.1:8081/albumart?uri=$ENC"
  curl -s -o /dev/null -w "albumart8082=%{http_code} size=%{size_download}\n" \
    "http://127.0.0.1:8082/albumart?uri=$ENC"
fi
echo '=== cover.js head ==='
head -c 400 /home/li/Traumuhr_Raspberry/multimedia/now/traum-cover.js; echo
""",
    timeout=25,
)
print(o.read().decode("utf-8", "replace"))
c.close()
