#!/bin/bash
# Raspotify/librespot onevent: cover metadata + Spotify volume → mpc + Pulse.
# Softvol range=0 (full PCM); phone keys → volume_changed → mpc UI%; Pulse stays 200% while >0.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/1000/bus}"
NOW=/home/li/Traumuhr_Raspberry/multimedia/now
mkdir -p "$NOW"

START_STAMP=/tmp/traum-spotify-vol-start

apply_ui_volume() {
  # $1 = 0..100 → mpc UI%; Pulse fixed 200% headroom (or mute at 0)
  local pct="${1:-}"
  [[ -z "$pct" ]] && return 0
  [[ "$pct" -lt 0 ]] && pct=0
  [[ "$pct" -gt 100 ]] && pct=100
  if [[ -x /usr/local/bin/traum-volume-apply.sh ]]; then
    /usr/local/bin/traum-volume-apply.sh "$pct" 2>/dev/null || true
  else
    mpc --quiet volume "$pct" 2>/dev/null || true
  fi
  echo "$(date -Is) apply_ui_volume pct=$pct event=${PLAYER_EVENT:-} VOLUME=${VOLUME:-}" >> /tmp/traum-spotify-vol.log 2>/dev/null || true
}

set_inactive() {
  python3 - <<'PY'
import json, time
from pathlib import Path
Path("/home/li/Traumuhr_Raspberry/multimedia/now/now.json").write_text(
  json.dumps({"active": False, "ts": time.time()}), encoding="utf-8")
PY
}

case "${PLAYER_EVENT:-}" in
  session_connected)
    mpc --quiet stop 2>/dev/null || true
    # Safe landing ~60% (not a ceiling)
    apply_ui_volume 60
    date +%s > "$START_STAMP" 2>/dev/null || true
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
  volume_changed)
    # Phone volume keys / Spotify slider → same mpc UI% as myMPD
    # Ignore Connect's cached volume sync for ~2s so start stays at 60%.
    if [[ -f "$START_STAMP" ]]; then
      now=$(date +%s)
      started=$(cat "$START_STAMP" 2>/dev/null || echo 0)
      if [[ $((now - started)) -lt 2 ]]; then
        apply_ui_volume 60
        echo "$(date -Is) hold_start60 VOLUME=${VOLUME:-}" >> /tmp/traum-spotify-vol.log 2>/dev/null || true
        exit 0
      fi
      rm -f "$START_STAMP" 2>/dev/null || true
    fi
    if [[ -n "${VOLUME:-}" ]]; then
      pct=$(( VOLUME * 100 / 65535 ))
      apply_ui_volume "$pct"
    fi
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
