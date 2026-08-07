#!/usr/bin/env python3
"""
Serve Spotify now-playing under myMPD origin (:8081/traum/) via nginx,
with CSP that allows /traum/ images + scripts. Fixes USB→Spotify cover stuck.
"""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

NGINX = r"""
# myMPD kiosk gateway — :8081 public, backend :8082, /traum/ = Spotify covers
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 8081 default_server;
    listen [::]:8081 default_server;
    server_name _;

    # Spotify now-playing (same origin as myMPD UI)
    location /traum/ {
        alias /home/li/Traumuhr_Raspberry/multimedia/now/;
        default_type application/octet-stream;
        types {
            application/json json;
            text/javascript js;
            image/jpeg jpg jpeg;
            image/png png;
        }
        add_header Cache-Control "no-store" always;
        add_header Access-Control-Allow-Origin "*" always;
        try_files $uri =404;
    }

    location / {
        proxy_pass http://127.0.0.1:8082;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_buffering off;
        proxy_read_timeout 3600s;

        # Override myMPD CSP so /traum/ script+img+fetch work
        proxy_hide_header Content-Security-Policy;
        add_header Content-Security-Policy "default-src 'none'; style-src 'self' 'unsafe-inline'; font-src 'self'; script-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' ws: wss:; manifest-src 'self'; media-src *; frame-src *; frame-ancestors *; base-uri 'none'" always;
        add_header X-Content-Type-Options nosniff always;
    }
}
"""

COVER_JS = r"""/* Traumuhr covers — same origin /traum/ */
(function () {
  var lastSpot = "", lastMpd = "", spotOn = false, lastTs = 0;

  function wipeMpd() {
    try { if (typeof clearCurrentCover === "function") clearCurrentCover(); } catch (e) {}
    document.querySelectorAll(
      "body > .albumartbg, #PlaybackCover .albumartbg, #footerCover .albumartbg, #FooterCover .albumartbg, footer .albumartbg"
    ).forEach(function (n) {
      if (n.id && String(n.id).indexOf("traumSpot") === 0) return;
      try { n.remove(); } catch (e) {}
    });
  }

  function ensure(parent, id) {
    var n = document.getElementById(id);
    if (n) return n;
    n = document.createElement("div");
    n.className = "albumartbg";
    n.id = id;
    (parent || document.body).insertBefore(n, (parent || document.body).firstChild);
    return n;
  }

  function setBg(n, url) {
    if (!n) return;
    n.style.backgroundImage = url ? 'url("' + url + '")' : "none";
    n.style.opacity = url ? "1" : "0";
    n.style.zIndex = "1";
  }

  function apply(url, title, artist) {
    document.body.classList.remove("traum-nocover");
    wipeMpd();
    if (!url) {
      document.body.classList.add("traum-nocover");
      return;
    }
    setBg(ensure(document.body, "traumSpotBg"), url);
    var fc = document.querySelector("#footerCover") || document.querySelector("#FooterCover");
    if (fc) setBg(ensure(fc, "traumSpotFoot"), url);
    var pc = document.querySelector("#PlaybackCover");
    if (pc) setBg(ensure(pc, "traumSpotPlay"), url);
    var t = document.querySelector("#footerTitle") || document.querySelector("footer .title");
    var a = document.querySelector("#footerArtist") || document.querySelector("footer .artist");
    if (t && title) t.textContent = title;
    if (a && artist) a.textContent = artist;
  }

  function clearSpot() {
    ["traumSpotBg", "traumSpotFoot", "traumSpotPlay"].forEach(function (id) {
      var n = document.getElementById(id);
      if (n) n.remove();
    });
  }

  function mpdKey() {
    try {
      var s = currentSong || {};
      return [settings.partition.state || "", s.uri || s.file || "", s.Title || ""].join("|");
    } catch (e) { return ""; }
  }

  function refreshMpd() {
    if (spotOn) return;
    var key = mpdKey(), play = false, uri = "", wimg = "", title = "", artist = "";
    try {
      play = settings.partition.state === "play";
      uri = (currentSong && (currentSong.uri || currentSong.file)) || "";
      title = (currentSong && (currentSong.Title || currentSong.name)) || "";
      artist = (currentSong && (currentSong.Artist || "")) || "";
      if (currentSong && currentSong.webradio && currentSong.webradio.Image)
        wimg = currentSong.webradio.Image;
    } catch (e) {}
    document.body.classList.toggle("traum-nocover", !play);
    if (!play) { wipeMpd(); return; }
    if (key && key !== lastMpd) {
      lastMpd = key;
      try {
        if (wimg) apply(wimg, title, artist);
        else if (uri && typeof setCurrentCover === "function") setCurrentCover(uri);
      } catch (e) {}
    }
  }

  function applySpot(j) {
    if (!j || !j.active) {
      if (spotOn) {
        spotOn = false; lastSpot = ""; lastTs = 0;
        clearSpot(); lastMpd = ""; refreshMpd();
      }
      return;
    }
    if (!spotOn) { spotOn = true; wipeMpd(); }
    spotOn = true;
    var url = j.cover_local || j.cover || "";
    var ts = j.ts || 0;
    if (url && (url !== lastSpot || ts !== lastTs)) {
      lastSpot = url; lastTs = ts;
      apply(url, j.title || "", j.artist || "");
    } else if (!url) {
      wipeMpd();
      document.body.classList.add("traum-nocover");
    }
  }

  function tick() {
    fetch("/traum/now.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(applySpot)
      .catch(function () {});
    refreshMpd();
  }

  setInterval(tick, 500);
  setTimeout(tick, 150);
  try {
    new MutationObserver(function () { if (spotOn) wipeMpd(); })
      .observe(document.body, { childList: true, subtree: true, attributes: true,
        attributeFilter: ["style"] });
  } catch (e) {}
})();
"""

CUSTOM_JS = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8")
# force loader to same-origin
CUSTOM_JS = CUSTOM_JS.replace(
    's.src = "http://127.0.0.1:8099/traum-cover.js?v=3";',
    's.src = "/traum/traum-cover.js?v=5";',
).replace(
    's.src = "http://127.0.0.1:8099/traum-cover.js?v=2";',
    's.src = "/traum/traum-cover.js?v=5";',
)
if "/traum/traum-cover.js" not in CUSTOM_JS:
    CUSTOM_JS = CUSTOM_JS.replace(
        "function loadCoverJs() {\n    if (document.getElementById(\"traumCoverJs\")) return;\n    var s = document.createElement(\"script\");\n    s.id = \"traumCoverJs\";\n    s.src = \"http://127.0.0.1:8099/traum-cover.js?v=3\";\n    document.head.appendChild(s);\n  }",
        "function loadCoverJs() {\n    if (document.getElementById(\"traumCoverJs\")) return;\n    var s = document.createElement(\"script\");\n    s.id = \"traumCoverJs\";\n    s.src = \"/traum/traum-cover.js?v=5\";\n    document.head.appendChild(s);\n  }",
    )

ONEVENT = r'''#!/bin/bash
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
NOW=/home/li/Traumuhr_Raspberry/multimedia/now
mkdir -p "$NOW"

case "$PLAYER_EVENT" in
  session_connected|playing|sink|loading)
    mpc --quiet stop 2>/dev/null || true
    python3 - <<'PY'
import json, time
from pathlib import Path
p = Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json")
try:
    d = json.loads(p.read_text(encoding="utf-8"))
except Exception:
    d = {}
d["active"] = True
d["ts"] = time.time()
if "title" not in d:
    d.update(title="", artist="", album="", cover="", cover_local="", uri="")
p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
PY
    ;;
  track_changed)
    mpc --quiet stop 2>/dev/null || true
    COVER=$(printf '%s\n' "${COVERS:-}" | head -n1)
    ARTIST=$(printf '%s\n' "${ARTISTS:-}" | head -n1)
    export COVER ARTIST NAME="${NAME:-}" ALBUM="${ALBUM:-}" URI="${URI:-}" TRACK_ID="${TRACK_ID:-}"
    python3 - <<'PY'
import json, os, time, urllib.request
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
        local = "/traum/cover.jpg?t=%d" % int(time.time())
    except Exception:
        local = ""
data = {
    "active": True,
    "title": os.environ.get("NAME", ""),
    "artist": os.environ.get("ARTIST", ""),
    "album": os.environ.get("ALBUM", ""),
    "cover": cover,
    "cover_local": local,
    "uri": os.environ.get("URI", ""),
    "track_id": os.environ.get("TRACK_ID", ""),
    "ts": time.time(),
}
(now / "now.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
PY
    ;;
  session_disconnected)
    python3 - <<'PY'
import json, time
from pathlib import Path
Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json").write_text(
  json.dumps({"active": False, "ts": time.time()}), encoding="utf-8")
PY
    ;;
esac
'''


def main() -> None:
    js = CUSTOM_JS.replace("\r\n", "\n")
    if len(js.encode()) > 7800:
        raise SystemExit(f"custom.js too big {len(js.encode())}")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    with sftp.file("/tmp/mympd-kiosk.conf", "w") as f:
        f.write(NGINX)
    with sftp.file("/tmp/traum-cover.js", "w") as f:
        f.write(COVER_JS)
    with sftp.file("/tmp/mympd-custom.js", "w") as f:
        f.write(js)
    with sftp.file("/tmp/onevent.sh", "w") as f:
        f.write(ONEVENT)
    sftp.close()

    remote = r"""
set -euo pipefail

# 1) myMPD → 8082
for d in /var/lib/mympd/config /var/lib/private/mympd/config; do
  [ -d "$d" ] || continue
  printf '%s' '8082' > "$d/http_port"
done

# 2) files
MM=/home/li/Traumuhr_Raspberry/multimedia
mkdir -p "$MM/now"
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 755 -o li -g li /tmp/onevent.sh /var/lib/raspotify/onevent.sh

# fix cover_local in existing now.json if active
python3 - <<'PY'
import json, time
from pathlib import Path
p = Path('/home/li/Traumuhr_Raspberry/multimedia/now/now.json')
if p.exists():
    d = json.loads(p.read_text(encoding='utf-8'))
    if d.get('active') and (p.parent / 'cover.jpg').exists():
        d['cover_local'] = '/traum/cover.jpg?t=%d' % int(time.time())
        p.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
PY

# 3) nginx site
install -m 644 /tmp/mympd-kiosk.conf /etc/nginx/sites-available/mympd-kiosk
ln -sfn /etc/nginx/sites-available/mympd-kiosk /etc/nginx/sites-enabled/mympd-kiosk
# avoid default site stealing 8081 if any
rm -f /etc/nginx/sites-enabled/default 2>/dev/null || true

# traumuhr-gateway stays on :80 — ok
nginx -t
systemctl restart mympd
sleep 1
systemctl reload nginx || systemctl restart nginx
sleep 1

# restart kiosk chromium + raspotify
pkill -f traum-chromium-mm || true
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart raspotify.service || true

sleep 1
echo '=== ports ==='
ss -lntp | grep -E ':8081|:8082|:80 ' || true
echo '=== traum ==='
curl -s -o /dev/null -w 'now=%{http_code}\n' http://127.0.0.1:8081/traum/now.json
curl -s -o /dev/null -w 'coverjs=%{http_code}\n' http://127.0.0.1:8081/traum/traum-cover.js
curl -s -o /dev/null -w 'jpg=%{http_code}\n' http://127.0.0.1:8081/traum/cover.jpg
curl -s -o /dev/null -w 'mympd=%{http_code}\n' http://127.0.0.1:8081/
curl -s -o /dev/null -w 'backend=%{http_code}\n' http://127.0.0.1:8082/
echo '=== csp ==='
curl -sI http://127.0.0.1:8081/ | tr -d '\r' | grep -i content-security
echo '=== loader ==='
curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*'
echo '=== now ==='
curl -s http://127.0.0.1:8081/traum/now.json; echo
"""
    b64 = base64.b64encode(remote.encode()).decode()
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

    # persist local copies
    (ROOT / "multimedia" / "traum-cover.js").write_text(COVER_JS, encoding="utf-8")
    (ROOT / "multimedia" / "mympd-custom.js").write_text(js, encoding="utf-8")
    (ROOT / "scripts" / "nginx-mympd-kiosk.conf").write_text(NGINX, encoding="utf-8")
    c.close()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
