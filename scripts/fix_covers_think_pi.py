#!/usr/bin/env python3
"""
Clean cover strategy (no more fighting myMPD):

1. USB/Radio/MPD  → myMPD native covers ONLY. Our JS never deletes them.
2. Spotify        → CSS overlay on top when now.json.active AND MPD not playing.
3. Stale Spotify  → ignored when MPD is playing; reset now.json inactive on disconnect.

Root bug: now.json stayed active:true + wipeMpd()/clearCurrentCover() destroyed USB art.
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

COVER_JS = r"""/* Traumuhr covers: MPD native + Spotify overlay (non-destructive) */
(function () {
  var lastSpot = "", lastTs = 0, lastMpd = "", spotShown = false;

  function mpdPlaying() {
    try { return settings.partition.state === "play"; } catch (e) { return false; }
  }

  function ensure(id, parent) {
    var n = document.getElementById(id);
    if (n) return n;
    n = document.createElement("div");
    n.className = "albumartbg traum-spot";
    n.id = id;
    (parent || document.body).insertBefore(n, (parent || document.body).firstChild);
    return n;
  }

  function showSpot(url, title, artist) {
    document.body.classList.add("traum-spotify");
    document.body.classList.remove("traum-nocover");
    var bg = ensure("traumSpotBg", document.body);
    bg.style.backgroundImage = 'url("' + url + '")';
    bg.style.opacity = "1";
    var fc = document.querySelector("#footerCover") || document.querySelector("#FooterCover");
    if (fc) {
      var f = ensure("traumSpotFoot", fc);
      f.style.backgroundImage = 'url("' + url + '")';
      f.style.opacity = "1";
    }
    var pc = document.querySelector("#PlaybackCover");
    if (pc) {
      var p = ensure("traumSpotPlay", pc);
      p.style.backgroundImage = 'url("' + url + '")';
      p.style.opacity = "1";
    }
    var t = document.querySelector("#footerTitle") || document.querySelector("footer .title");
    var a = document.querySelector("#footerArtist") || document.querySelector("footer .artist");
    if (t && title) t.textContent = title;
    if (a && artist) a.textContent = artist;
    spotShown = true;
  }

  function hideSpot() {
    if (!spotShown && !document.body.classList.contains("traum-spotify")) return;
    document.body.classList.remove("traum-spotify");
    ["traumSpotBg", "traumSpotFoot", "traumSpotPlay"].forEach(function (id) {
      var n = document.getElementById(id);
      if (n) n.remove();
    });
    lastSpot = "";
    lastTs = 0;
    spotShown = false;
  }

  /* Gentle MPD refresh only — never clearCurrentCover / never remove albumartbg */
  function nudgeMpd() {
    if (mpdPlaying() === false) return;
    hideSpot();
    var key = "", uri = "";
    try {
      var s = currentSong || {};
      uri = s.uri || s.file || "";
      key = [uri, s.Title || "", s.Artist || ""].join("|");
    } catch (e) { return; }
    if (!key || key === lastMpd) return;
    lastMpd = key;
    try {
      if (uri && typeof setCurrentCover === "function") setCurrentCover(uri);
    } catch (e) {}
  }

  function onNow(j) {
    /* USB/Radio playing always wins */
    if (mpdPlaying()) {
      hideSpot();
      nudgeMpd();
      return;
    }
    if (!j || !j.active) {
      hideSpot();
      return;
    }
    var url = j.cover_local || "";
    if (!url) {
      /* Spotify connected but no art yet — hide MPD via CSS only, no DOM wipe */
      document.body.classList.add("traum-spotify");
      return;
    }
    if (url !== lastSpot || (j.ts || 0) !== lastTs) {
      lastSpot = url;
      lastTs = j.ts || 0;
      showSpot(url, j.title || "", j.artist || "");
    }
  }

  function tick() {
    if (mpdPlaying()) {
      hideSpot();
      nudgeMpd();
    }
    fetch("/traum/now.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(onNow)
      .catch(function () {});
  }

  setInterval(tick, 800);
  setTimeout(tick, 200);
})();
"""

CSS_ADD = """
/* Spotify overlay: hide myMPD layers without deleting them */
body.traum-spotify > .albumartbg:not(.traum-spot) {
  opacity: 0 !important;
  z-index: -10 !important;
}
body.traum-spotify #footerCover > .albumartbg:not(.traum-spot),
body.traum-spotify #FooterCover > .albumartbg:not(.traum-spot),
body.traum-spotify #PlaybackCover > .albumartbg:not(.traum-spot) {
  opacity: 0 !important;
}
body > .albumartbg.traum-spot,
#traumSpotBg {
  position: fixed !important;
  inset: 0 !important;
  width: var(--traum-vw) !important;
  height: var(--traum-vh) !important;
  background-repeat: no-repeat !important;
  background-position: center center !important;
  background-size: var(--traum-bg-size, 70%) !important;
  pointer-events: none !important;
  z-index: 0 !important;
}
#traumSpotFoot, #traumSpotPlay {
  position: absolute !important;
  inset: 0 !important;
  width: 100% !important;
  height: 100% !important;
  background-size: cover !important;
  background-position: center !important;
  pointer-events: none !important;
}
"""

ONEVENT = r'''#!/bin/bash
# Spotify metadata only — never touch MPD covers in the browser
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
NOW=/home/li/Traumuhr_Raspberry/multimedia/now
mkdir -p "$NOW"

set_inactive() {
  python3 - <<'PY'
import json, time
from pathlib import Path
Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json").write_text(
  json.dumps({"active": False, "ts": time.time()}), encoding="utf-8")
PY
}

case "$PLAYER_EVENT" in
  session_connected)
    mpc --quiet stop 2>/dev/null || true
    python3 - <<'PY'
import json, time
from pathlib import Path
p = Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json")
d = {"active": True, "title": "", "artist": "", "album": "", "cover": "", "cover_local": "", "uri": "", "ts": time.time()}
p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
PY
    ;;
  playing|sink|loading)
    mpc --quiet stop 2>/dev/null || true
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
    try:
        req = urllib.request.Request(cover, headers={"User-Agent": "Traumuhr/1.0"})
        with urllib.request.urlopen(req, timeout=12) as r:
            (now / "cover.jpg").write_bytes(r.read())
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
  session_disconnected|stopped)
    # stopped alone can fire between tracks — only clear on disconnect
    if [ "$PLAYER_EVENT" = "session_disconnected" ]; then
      set_inactive
    fi
    ;;
esac
'''


def main() -> None:
    css_path = ROOT / "multimedia" / "mympd-custom.css"
    css = css_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    # remove old destructive nocover rules if present; append clean spotify CSS
    if "body.traum-spotify" not in css:
        css = css.rstrip() + "\n" + CSS_ADD
    else:
        # replace from marker
        pass
    # soften old traum-nocover (was hiding covers on pause)
    css = css.replace(
        """/* Spotify / MPD pause|stop: Cover vom Screen */
body.traum-nocover > .albumartbg {
  display: none !important;
  opacity: 0 !important;
}
""",
        "",
    )

    js_path = ROOT / "multimedia" / "mympd-custom.js"
    js = js_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    js = js.replace("/traum/traum-cover.js?v=5", "/traum/traum-cover.js?v=7")
    js = js.replace("/traum/traum-cover.js?v=3", "/traum/traum-cover.js?v=7")
    if len(js.encode()) > 7800:
        raise SystemExit("custom.js too large")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    with sftp.file("/tmp/traum-cover.js", "w") as f:
        f.write(COVER_JS)
    with sftp.file("/tmp/mympd-custom.js", "w") as f:
        f.write(js)
    with sftp.file("/tmp/mympd-custom.css", "w") as f:
        f.write(css)
    with sftp.file("/tmp/onevent.sh", "w") as f:
        f.write(ONEVENT)
    sftp.close()

    remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
install -m 755 -o li -g li /tmp/onevent.sh /var/lib/raspotify/onevent.sh

# CRITICAL: clear stale Spotify active flag
python3 - <<'PY'
import json, time
from pathlib import Path
Path('/home/li/Traumuhr_Raspberry/multimedia/now/now.json').write_text(
  json.dumps({"active": False, "ts": time.time()}), encoding='utf-8')
print('now.json reset inactive')
PY

pkill -f traum-chromium-mm || true
rm -rf /tmp/traum-chromium-mm/Default/Service\ Worker* \
       /tmp/traum-chromium-mm/Default/Cache \
       /tmp/traum-chromium-mm/Default/Code\ Cache 2>/dev/null || true

# ensure mpd playing so USB cover can show — user controls; just unpause if stopped weird
# do not force play

systemctl restart mympd
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart raspotify.service || true
sleep 2
echo -n 'now='; cat "$MM/now/now.json"; echo
echo -n 'loader='; curl -s http://127.0.0.1:8081/custom.js | grep -o '/traum/traum-cover.js?v=[0-9]*'
echo
curl -s -o /dev/null -w 'coverjs=%{http_code} css=%{http_code}\n' \
  http://127.0.0.1:8081/traum/traum-cover.js http://127.0.0.1:8081/custom.css
# albumart follow redirects
FILE=$(runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus mpc -f '%file%' current 2>/dev/null || true)
if [ -n "$FILE" ]; then
  ENC=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1], safe=''))" "$FILE")
  curl -sL -o /tmp/aa.jpg -w 'albumart=%{http_code} bytes=%{size_download}\n' \
    "http://127.0.0.1:8081/albumart?offset=0&uri=$ENC"
  file /tmp/aa.jpg 2>/dev/null || true
fi
"""
    b64 = base64.b64encode(remote.encode()).decode()
    chan = c.get_transport().open_session()
    chan.get_pty()
    chan.settimeout(60)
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

    (ROOT / "multimedia" / "traum-cover.js").write_text(COVER_JS, encoding="utf-8")
    (ROOT / "multimedia" / "mympd-custom.js").write_text(js, encoding="utf-8")
    (ROOT / "multimedia" / "mympd-custom.css").write_text(css, encoding="utf-8")
    c.close()
    print(
        "DONE — Bitte Multimedia neu oeffnen.\n"
        "USB: nur noch myMPD-Cover. Spotify: Overlay nur wenn Connect aktiv und MPD nicht spielt.",
        flush=True,
    )


if __name__ == "__main__":
    main()
