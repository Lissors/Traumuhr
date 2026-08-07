#!/usr/bin/env python3
"""Deploy Traumuhr /uhr nav + live/video/sounds tweaks."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
files = {
    "uhr.html": ROOT / "traumuhr" / "webpages" / "uhr.html",
    "live.html": ROOT / "traumuhr" / "webpages" / "live.html",
    "zeit.html": ROOT / "traumuhr" / "webpages" / "zeit.html",
    "video.html": ROOT / "traumuhr" / "webpages" / "video.html",
    "sounds.html": ROOT / "traumuhr" / "webpages" / "sounds.html",
    "sd.html": ROOT / "traumuhr" / "webpages" / "sd.html",
    "brightness.py": ROOT / "traumuhr" / "brightness.py",
}
for p in files.values():
    assert p.is_file(), p
uhr = files["uhr.html"].read_text(encoding="utf-8")
assert ">Hauptmenü</a>" in uhr and "← Hauptmenü" not in uhr
assert 'href="/live">Live</a>' in uhr
assert "panelPower" not in files["video.html"].read_text(encoding="utf-8")
assert 'href="/uhr">Zurück</a>' in files["sounds.html"].read_text(encoding="utf-8")
assert 'panel_power": True' in files["brightness.py"].read_text(encoding="utf-8")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
for name, path in files.items():
    with sftp.file(f"/tmp/{name}", "w") as f:
        f.write(path.read_text(encoding="utf-8").replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
WP=/home/li/Traumuhr_Raspberry/traumuhr/webpages
TU=/home/li/Traumuhr_Raspberry/traumuhr
for f in uhr.html live.html zeit.html video.html sounds.html sd.html; do
  install -m 644 -o li -g li "/tmp/$f" "$WP/$f"
done
install -m 644 -o li -g li /tmp/brightness.py "$TU/brightness.py"
# Traumuhr-App neu laden falls als Modul
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user restart traumuhr.service 2>/dev/null || true
systemctl restart traumuhr.service 2>/dev/null || true
sleep 0.8
echo uhr=$(curl -s http://127.0.0.1:8080/uhr | grep -o 'Hauptmenü\|Live' | tr '\n' ' ')
echo live=$(curl -s http://127.0.0.1:8080/live | grep -o '<h2>[^<]*</h2>\|href="/uhr"' | head -3 | tr '\n' ' ')
echo video_no_wlopm=$(curl -s http://127.0.0.1:8080/video | grep -c panelPower || true)
echo sounds_back=$(curl -s http://127.0.0.1:8080/sounds | grep -c 'href="/uhr">Zurück' || true)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(60)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
