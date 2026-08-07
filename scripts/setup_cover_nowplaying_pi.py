#!/usr/bin/env python3
"""Deploy Spotify→now.json + cover HTTP server + myMPD custom assets."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE_SETUP = r"""
set -euo pipefail
NOW=/home/li/Traumuhr_Raspberry/multimedia/now
mkdir -p "$NOW"
chown -R li:li /home/li/Traumuhr_Raspberry/multimedia

# onevent: MPD stop + Spotify metadata/cover
cat > /var/lib/raspotify/onevent.sh <<'EOS'
#!/bin/bash
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
NOW=/home/li/Traumuhr_Raspberry/multimedia/now
mkdir -p "$NOW"

write_inactive() {
  python3 - <<'PY'
import json
from pathlib import Path
p = Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json")
p.write_text(json.dumps({
  "active": False, "title": "", "artist": "", "album": "",
  "cover": "", "cover_local": "", "uri": ""
}, ensure_ascii=False), encoding="utf-8")
PY
}

case "$PLAYER_EVENT" in
  session_connected|playing|sink)
    mpc --quiet stop 2>/dev/null || true
    ;;
  track_changed)
    mpc --quiet stop 2>/dev/null || true
    COVER=$(printf '%s\n' "${COVERS:-}" | head -n1)
    ARTIST=$(printf '%s\n' "${ARTISTS:-}" | head -n1)
    export COVER ARTIST
    export NAME="${NAME:-}" ALBUM="${ALBUM:-}" URI="${URI:-}" TRACK_ID="${TRACK_ID:-}"
    python3 - <<'PY'
import json, os, urllib.request
from pathlib import Path
now = Path("/home/li/Traumuhr_Raspberry/multimedia/now")
now.mkdir(parents=True, exist_ok=True)
cover = os.environ.get("COVER", "").strip()
local = ""
if cover:
    dest = now / "cover.jpg"
    try:
        req = urllib.request.Request(cover, headers={"User-Agent": "Traumuhr/1.0"})
        with urllib.request.urlopen(req, timeout=12) as r:
            dest.write_bytes(r.read())
        local = "http://127.0.0.1:8099/cover.jpg"
    except Exception:
        local = cover
data = {
    "active": True,
    "title": os.environ.get("NAME", ""),
    "artist": os.environ.get("ARTIST", ""),
    "album": os.environ.get("ALBUM", ""),
    "cover": cover,
    "cover_local": local or cover,
    "uri": os.environ.get("URI", ""),
    "track_id": os.environ.get("TRACK_ID", ""),
}
(now / "now.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
PY
    ;;
  session_disconnected)
    write_inactive
    ;;
  stopped)
    # only clear if session ended; keep art while paused
    ;;
esac
EOS
chmod 755 /var/lib/raspotify/onevent.sh
chown li:li /var/lib/raspotify/onevent.sh

# default now.json
python3 - <<'PY'
import json
from pathlib import Path
p = Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json")
if not p.exists():
    p.write_text(json.dumps({"active": False}), encoding="utf-8")
PY

# now HTTP server (user)
install -m 755 /home/li/Traumuhr_Raspberry/multimedia/traum-now-server.py \
  /usr/local/bin/traum-now-server.py
UNIT=/home/li/.config/systemd/user/traum-now.service
mkdir -p /home/li/.config/systemd/user
cat > "$UNIT" <<'EOF'
[Unit]
Description=Traumuhr now-playing cover server (:8099)
After=network.target

[Service]
Type=simple
Restart=always
RestartSec=2
Environment=TRAUM_NOW_ROOT=/home/li/Traumuhr_Raspberry/multimedia/now
Environment=TRAUM_NOW_PORT=8099
ExecStart=/usr/bin/python3 /usr/local/bin/traum-now-server.py

[Install]
WantedBy=default.target
EOF
chown -R li:li /home/li/.config/systemd /home/li/Traumuhr_Raspberry/multimedia

# symlink cover.js into now/
ln -sfn /home/li/Traumuhr_Raspberry/multimedia/traum-cover.js \
  /home/li/Traumuhr_Raspberry/multimedia/now/traum-cover.js

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user enable --now traum-now.service
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart raspotify.service
sleep 1
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active traum-now.service
curl -s -o /dev/null -w 'now_http=%{http_code}\n' http://127.0.0.1:8099/now.json || true
curl -s -o /dev/null -w 'cover_js=%{http_code}\n' http://127.0.0.1:8099/traum-cover.js || true
"""


def main() -> int:
    js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8").replace("\r\n", "\n")
    css = (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8").replace("\r\n", "\n")
    cover = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8").replace("\r\n", "\n")
    server = (ROOT / "multimedia" / "traum-now-server.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    jsb = js.encode("utf-8")
    if len(jsb) > 7800:
        raise SystemExit(f"custom.js too large: {len(jsb)}")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    for local, remote in (
        (js, "/tmp/mympd-custom.js"),
        (css, "/tmp/mympd-custom.css"),
        (cover, "/tmp/traum-cover.js"),
        (server, "/tmp/traum-now-server.py"),
    ):
        with sftp.file(remote, "w") as f:
            f.write(local)
    sftp.close()

    install = r"""
set -e
MM=/home/li/Traumuhr_Raspberry/multimedia
mkdir -p "$MM/now"
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
install -m 755 -o li -g li /tmp/traum-now-server.py "$MM/traum-now-server.py"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
pkill -f traum-chromium-mm || true
rm -rf /tmp/traum-chromium-mm/Default/Service\ Worker* \
       /tmp/traum-chromium-mm/Default/Cache \
       /tmp/traum-chromium-mm/Default/Code\ Cache 2>/dev/null || true
systemctl restart mympd
"""
    for script in (install, REMOTE_SETUP):
        b64 = base64.b64encode(script.encode()).decode()
        chan = c.get_transport().open_session()
        chan.settimeout(90)
        chan.get_pty()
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
        print(out.decode("utf-8", "replace"), flush=True)

    _, o, _ = c.exec_command(
        "echo -n 'js '; curl -s http://127.0.0.1:8081/custom.js | wc -c; "
        "echo -n 'cover_loader '; curl -s http://127.0.0.1:8081/custom.js | grep -c traum-cover || true; "
        "curl -s http://127.0.0.1:8099/now.json; echo; "
        "curl -s -o /dev/null -w 'coverjs=%{http_code} bytes=%{size_download}\\n' http://127.0.0.1:8099/traum-cover.js",
        timeout=20,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    print("DONE — Multimedia neu oeffnen; Spotify-Cover erscheint bei Trackwechsel.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
