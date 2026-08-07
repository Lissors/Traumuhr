#!/usr/bin/env python3
"""Fix: clear USB/MPD covers immediately when Spotify Connect starts."""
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

ONEVENT = r'''#!/bin/bash
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
NOW=/home/li/Traumuhr_Raspberry/multimedia/now
mkdir -p "$NOW"

write_json() {
  python3 - "$@" <<'PY'
import json, sys
from pathlib import Path
active = sys.argv[1] == "1"
data = {
  "active": active,
  "title": sys.argv[2] if len(sys.argv) > 2 else "",
  "artist": sys.argv[3] if len(sys.argv) > 3 else "",
  "album": sys.argv[4] if len(sys.argv) > 4 else "",
  "cover": sys.argv[5] if len(sys.argv) > 5 else "",
  "cover_local": sys.argv[6] if len(sys.argv) > 6 else "",
  "uri": sys.argv[7] if len(sys.argv) > 7 else "",
  "track_id": sys.argv[8] if len(sys.argv) > 8 else "",
  "ts": __import__("time").time(),
}
Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json").write_text(
  json.dumps(data, ensure_ascii=False), encoding="utf-8"
)
PY
}

case "$PLAYER_EVENT" in
  session_connected|playing|sink|loading)
    mpc --quiet stop 2>/dev/null || true
    # sofort active — UI loescht altes USB-Cover, auch ohne Bild noch
    if [[ ! -f "$NOW/now.json" ]] || ! grep -q '"active": true' "$NOW/now.json" 2>/dev/null; then
      write_json 1 "" "" "" "" "" "" ""
    else
      # keep metadata, bump active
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
p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
PY
    fi
    ;;
  track_changed)
    mpc --quiet stop 2>/dev/null || true
    COVER=$(printf '%s\n' "${COVERS:-}" | head -n1)
    ARTIST=$(printf '%s\n' "${ARTISTS:-}" | head -n1)
    export COVER ARTIST
    export NAME="${NAME:-}" ALBUM="${ALBUM:-}" URI="${URI:-}" TRACK_ID="${TRACK_ID:-}"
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
        # cache-bust so browser reloads
        local = "http://127.0.0.1:8099/cover.jpg?t=%d" % int(time.time())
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
    "ts": time.time(),
}
(now / "now.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
PY
    ;;
  session_disconnected)
    write_json 0
    ;;
esac
'''

COVER_JS = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8")

NEW_COVER = r'''/* Traumuhr: Cover Screen + Footer — Quelle MPD oder Spotify */
(function () {
  var lastSpot = "", lastMpd = "", spotOn = false, clearing = false, lastTs = 0;

  function el(sel) { return document.querySelector(sel); }

  function wipeMpdCovers() {
    try { if (typeof clearCurrentCover === "function") clearCurrentCover(); } catch (e) {}
    document.querySelectorAll(
      "body > .albumartbg, #PlaybackCover .albumartbg, #footerCover .albumartbg, #FooterCover .albumartbg, footer .albumartbg"
    ).forEach(function (n) {
      if (n.id && n.id.indexOf("traumSpot") === 0) return;
      n.remove();
    });
  }

  function ensureBg(parent, id) {
    var n = parent && parent.querySelector(":scope > .albumartbg#" + id);
    if (n) return n;
    n = id ? document.getElementById(id) : null;
    if (n) return n;
    if (!parent) parent = document.body;
    n = document.createElement("div");
    n.className = "albumartbg";
    n.id = id;
    parent.insertBefore(n, parent.firstChild);
    return n;
  }

  function setBg(node, url) {
    if (!node) return;
    node.style.backgroundImage = url ? 'url("' + url + '")' : "none";
    node.style.opacity = url ? "1" : "0";
    if (url) node.style.zIndex = "0";
  }

  function setMeta(title, artist) {
    var selsT = ["#footerTitle", "#FooterTitle", "#currentTitle", "footer .title", "#PlaybackTitle"];
    var selsA = ["#footerArtist", "#FooterArtist", "#currentArtist", "footer .artist", "#PlaybackArtist"];
    var i, n;
    for (i = 0; i < selsT.length; i++) {
      n = el(selsT[i]); if (n && title) { n.textContent = title; break; }
    }
    for (i = 0; i < selsA.length; i++) {
      n = el(selsA[i]); if (n && artist) { n.textContent = artist; break; }
    }
  }

  function applyUrl(url, title, artist) {
    document.body.classList.remove("traum-nocover");
    wipeMpdCovers();
    if (!url) return;
    setBg(ensureBg(document.body, "traumSpotBg"), url);
    var fc = el("#footerCover") || el("#FooterCover") || el("footer .cover");
    if (fc) setBg(ensureBg(fc, "traumSpotFoot"), url);
    var pc = el("#PlaybackCover");
    if (pc) setBg(ensureBg(pc, "traumSpotPlay"), url);
    setMeta(title || "", artist || "");
  }

  function clearSpotNodes() {
    ["traumSpotBg", "traumSpotFoot", "traumSpotPlay"].forEach(function (id) {
      var n = document.getElementById(id);
      if (n) n.remove();
    });
  }

  function streamArt(bg) {
    return /albumart[^"]*uri=https?%3A/i.test(bg || "");
  }

  function clearBrokenStream() {
    if (clearing || spotOn) return;
    var nodes = document.querySelectorAll(
      "body > .albumartbg, #PlaybackCover > .albumartbg, #footerCover > .albumartbg"
    );
    var i, bad = false;
    for (i = 0; i < nodes.length; i++) {
      if (streamArt(nodes[i].style.backgroundImage)) { bad = true; break; }
    }
    if (!bad) return;
    clearing = true;
    try {
      if (typeof clearCurrentCover === "function") clearCurrentCover();
      for (i = 0; i < nodes.length; i++) {
        if (streamArt(nodes[i].style.backgroundImage)) nodes[i].remove();
      }
    } catch (e) {}
    clearing = false;
  }

  function mpdKey() {
    try {
      var s = currentSong || {};
      return [settings.partition.state || "", s.uri || s.file || "", s.Title || s.name || ""].join("|");
    } catch (e) { return ""; }
  }

  function refreshMpd() {
    if (spotOn) return;
    var key = mpdKey(), play = false, uri = "", title = "", artist = "", wimg = "";
    try {
      play = settings.partition.state === "play";
      uri = (currentSong && (currentSong.uri || currentSong.file)) || "";
      title = (currentSong && (currentSong.Title || currentSong.name)) || "";
      artist = (currentSong && (currentSong.Artist || "")) || "";
      if (currentSong && currentSong.webradio && currentSong.webradio.Image)
        wimg = currentSong.webradio.Image;
    } catch (e) {}
    document.body.classList.toggle("traum-nocover", !play && !spotOn);
    if (!play) {
      wipeMpdCovers();
      return;
    }
    if (key && key !== lastMpd) {
      lastMpd = key;
      try {
        if (wimg) applyUrl(wimg, title, artist);
        else if (uri && typeof setCurrentCover === "function") setCurrentCover(uri);
        else if (typeof setCurrentCover === "function" && currentSong)
          setCurrentCover(currentSong);
      } catch (e) {}
    }
    clearBrokenStream();
  }

  function applySpot(j) {
    if (!j || !j.active) {
      if (spotOn) {
        spotOn = false;
        lastSpot = "";
        lastTs = 0;
        clearSpotNodes();
        lastMpd = "";
        refreshMpd();
      }
      return;
    }
    /* Spotify aktiv: USB/MPD-Cover sofort weg */
    if (!spotOn) {
      spotOn = true;
      wipeMpdCovers();
      document.body.classList.remove("traum-nocover");
    }
    spotOn = true;
    var url = j.cover_local || j.cover || "";
    var ts = j.ts || 0;
    if (url && (url !== lastSpot || ts !== lastTs)) {
      lastSpot = url;
      lastTs = ts;
      applyUrl(url, j.title || "", j.artist || "");
    } else if (!url) {
      /* noch kein Cover — trotzdem altes weg */
      wipeMpdCovers();
      document.body.classList.add("traum-nocover");
    }
  }

  function pollSpot() {
    fetch("http://127.0.0.1:8099/now.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(applySpot)
      .catch(function () {});
  }

  function tick() {
    pollSpot();
    refreshMpd();
  }

  setInterval(tick, 500);
  setTimeout(tick, 200);
  try {
    new MutationObserver(function () {
      if (spotOn) wipeMpdCovers();
      else clearBrokenStream();
    }).observe(document.body, { childList: true, subtree: true, attributes: true,
      attributeFilter: ["style"] });
  } catch (e) {}
})();
'''

def main() -> None:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    with sftp.file("/tmp/traum-cover.js", "w") as f:
        f.write(NEW_COVER.replace("\r\n", "\n"))
    with sftp.file("/tmp/onevent.sh", "w") as f:
        f.write(ONEVENT.replace("\r\n", "\n"))
    sftp.close()

    remote = r"""
set -e
install -m 644 -o li -g li /tmp/traum-cover.js /home/li/Traumuhr_Raspberry/multimedia/traum-cover.js
ln -sfn /home/li/Traumuhr_Raspberry/multimedia/traum-cover.js /home/li/Traumuhr_Raspberry/multimedia/now/traum-cover.js
install -m 755 -o li -g li /tmp/onevent.sh /var/lib/raspotify/onevent.sh
# reset now.json inactive until next connect
python3 - <<'PY'
import json
from pathlib import Path
Path('/home/li/Traumuhr_Raspberry/multimedia/now/now.json').write_text(
  json.dumps({"active": False, "title":"", "artist":"", "cover":"", "cover_local":""}), encoding='utf-8')
PY
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traum-now.service raspotify.service
sleep 1
curl -s http://127.0.0.1:8099/now.json; echo
curl -s -o /dev/null -w 'coverjs=%{http_code} size=%{size_download}\n' http://127.0.0.1:8099/traum-cover.js
"""
    b64 = base64.b64encode(remote.encode()).decode()
    chan = c.get_transport().open_session()
    chan.settimeout(60)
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
    # also write local file
    (ROOT / "multimedia" / "traum-cover.js").write_text(NEW_COVER.replace("\r\n", "\n"), encoding="utf-8")
    c.close()
    print("DONE — Multimedia neu laden, dann USB→Spotify testen", flush=True)

if __name__ == "__main__":
    main()
