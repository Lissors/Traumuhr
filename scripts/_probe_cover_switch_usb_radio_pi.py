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
mpc status | head -5
mpc -f '%file%|%title%|%artist%|%album%' current
echo '=== cover.js ==='
wc -c /home/li/Traumuhr_Raspberry/multimedia/now/traum-cover.js
grep -n 'setCurrentCover\|nudgeMpd\|lastMpd\|wipe\|clearCurrent' \
  /home/li/Traumuhr_Raspberry/multimedia/now/traum-cover.js | head -30
echo '=== custom.js loader ==='
curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*'
echo '=== mympd setCurrentCover in combined ==='
curl -s http://127.0.0.1:8081/js/combined.js 2>/dev/null | head -c 20
# try uncompressed
python3 - <<'PY'
import gzip, urllib.request, re
raw = urllib.request.urlopen('http://127.0.0.1:8081/js/combined.js', timeout=30).read()
js = gzip.decompress(raw).decode('utf-8','replace') if raw[:2]==b'\x1f\x8b' else raw.decode('utf-8','replace')
for needle in ['function setCurrentCover', 'clearCurrentCover', 'setAlbumArt', 'albumartbg']:
    print(needle, js.count(needle))
i = js.find('function setCurrentCover')
print('--- setCurrentCover snippet ---')
print(js[i:i+500] if i>=0 else 'NOT FOUND')
i = js.find('clearCurrentCover')
print('--- clearCurrentCover snippet ---')
print(js[max(0,i-80):i+350] if i>=0 else 'NOT FOUND')
PY
""",
    timeout=45,
)
print(o.read().decode("utf-8", "replace"))
c.close()
