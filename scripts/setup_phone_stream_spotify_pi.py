#!/usr/bin/env python3
"""Enable phone local-playback stream + fix Spotify Connect visibility on Pi."""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REMOTE = "/home/li/Traumuhr_Raspberry"

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def api(method: str, params: dict | None = None) -> dict:
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    # 1) Update local mpd.conf with httpd stream (keep PipeWire)
    mpd_path = ROOT / "multimedia" / "mpd.conf"
    conf = mpd_path.read_text(encoding="utf-8")
    if 'type        "httpd"' not in conf and "type\t\t\"httpd\"" not in conf:
        conf = conf.rstrip() + """

# myMPD lokale Wiedergabe (Handy-Browser) — myMPD proxied /stream/
audio_output {
    type            "httpd"
    name            "HTTP Stream"
    encoder         "lame"
    port            "8000"
    bind_to_address "127.0.0.1"
    bitrate         "128"
    format          "44100:16:1"
    always_on       "yes"
    tags            "yes"
}
"""
        mpd_path.write_text(conf.replace("\r\n", "\n"), encoding="utf-8")
        print("mpd.conf: httpd output added")
    else:
        print("mpd.conf: httpd already present")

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

    # upload mpd.conf + onevent
    sftp = c.open_sftp()
    sftp.put(str(mpd_path), f"{REMOTE}/multimedia/mpd.conf")
    sftp.put(
        str(ROOT / "multimedia" / "spotify_onevent.sh"),
        f"{REMOTE}/multimedia/spotify_onevent.sh",
    )
    sftp.chmod(f"{REMOTE}/multimedia/spotify_onevent.sh", 0o755)
    sftp.close()

    remote = f"""
set -e
export DEBIAN_FRONTEND=noninteractive

# lame encoder for MPD httpd (Safari/iOS)
apt-get install -y -qq lame avahi-utils 2>/dev/null || apt-get install -y lame avahi-utils

# --- MPD restart with new conf ---
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
# run user unit as li
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \\
  systemctl --user restart traumuhr-mpd || true
sleep 2
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \\
  systemctl --user is-active traumuhr-mpd
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 mpc outputs || true
# enable both outputs
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 mpc enable 1 || true
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 mpc enable 2 || true
ss -lntp | grep 8000 || echo 'WARN: no listen on 8000'
curl -sI http://127.0.0.1:8000/ | head -5 || true

# --- Raspotify: visible Connect device "Traumuhr" via PipeWire/Pulse ---
systemctl enable avahi-daemon
systemctl restart avahi-daemon

CONF=/etc/raspotify/conf
if [ -f "$CONF" ]; then
  # name
  sed -i 's/^#\\?LIBRESPOT_NAME=.*/LIBRESPOT_NAME="Traumuhr"/' "$CONF"
  grep -q '^LIBRESPOT_NAME=' "$CONF" || echo 'LIBRESPOT_NAME="Traumuhr"' >> "$CONF"

  # discovery / zeroconf
  sed -i 's/^#\\?LIBRESPOT_DISABLE_DISCOVERY=.*/#LIBRESPOT_DISABLE_DISCOVERY=/' "$CONF"
  sed -i 's/^#\\?LIBRESPOT_ZEROCONF_BACKEND=.*/LIBRESPOT_ZEROCONF_BACKEND=avahi/' "$CONF"
  grep -q '^LIBRESPOT_ZEROCONF_BACKEND=' "$CONF" || echo 'LIBRESPOT_ZEROCONF_BACKEND=avahi' >> "$CONF"
  sed -i 's/^#\\?LIBRESPOT_DEVICE_TYPE=.*/LIBRESPOT_DEVICE_TYPE=speaker/' "$CONF"
  grep -q '^LIBRESPOT_DEVICE_TYPE=' "$CONF" || echo 'LIBRESPOT_DEVICE_TYPE=speaker' >> "$CONF"

  # audio → PipeWire via pulse
  sed -i 's/^#\\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' "$CONF"
  grep -q '^LIBRESPOT_BACKEND=' "$CONF" || echo 'LIBRESPOT_BACKEND=pulseaudio' >> "$CONF"
  sed -i 's/^#\\?LIBRESPOT_BITRATE=.*/LIBRESPOT_BITRATE=160/' "$CONF"
  grep -q '^LIBRESPOT_BITRATE=' "$CONF" || echo 'LIBRESPOT_BITRATE=160' >> "$CONF"

  # logging (help debug)
  sed -i 's/^LIBRESPOT_QUIET=/#LIBRESPOT_QUIET=/' "$CONF"
  sed -i 's/^#\\?LIBRESPOT_VERBOSE=.*/LIBRESPOT_VERBOSE=/' "$CONF"
  grep -q '^LIBRESPOT_VERBOSE=' "$CONF" || echo 'LIBRESPOT_VERBOSE=' >> "$CONF"

  # onevent pause MPD
  sed -i '/LIBRESPOT_ONEVENT=/d' "$CONF"
  echo 'LIBRESPOT_ONEVENT="{REMOTE}/multimedia/spotify_onevent.sh"' >> "$CONF"
  chmod +x {REMOTE}/multimedia/spotify_onevent.sh
fi

# Allow raspotify to talk to user PipeWire/Pulse (no SupplementaryGroups — breaks spawn)
mkdir -p /etc/systemd/system/raspotify.service.d
cat > /etc/systemd/system/raspotify.service.d/pulse.conf << 'EOF'
[Service]
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
EOF
if [ -S /run/user/1000/pulse/native ]; then
  chmod 777 /run/user/1000/pulse/native 2>/dev/null || true
  chmod 755 /run/user/1000 /run/user/1000/pulse 2>/dev/null || true
fi

systemctl daemon-reload
systemctl enable raspotify
systemctl restart raspotify
sleep 2
systemctl is-active raspotify
journalctl -u raspotify -n 25 --no-pager || true
echo '=== zeroconf ==='
avahi-browse -r _spotify-connect._tcp -t 2>&1 | head -40 || true
ss -luntp | grep -E 'librespot|4070|5353' || true
"""
    # fix REMOTE interpolation in onevent line - already in f-string via {REMOTE}
    remote = remote.replace("{REMOTE}", REMOTE)

    b64 = base64.b64encode(remote.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=300,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()

    # 2) myMPD: local playback + media session via API
    print("=== myMPD settings ===", flush=True)
    try:
        # get current to merge
        cur = api("MYMPD_API_SETTINGS_GET")["result"]
        ws = dict(cur.get("webuiSettings") or {})
        ws["enableLocalPlayback"] = True
        # SETTINGS_SET wants flat params for many fields; try dedicated fields
        r1 = api(
            "MYMPD_API_SETTINGS_SET",
            {
                "enableLocalPlayback": True,
                "mediaSession": True,
                "footerVolumeLevel": True,
            },
        )
        print("SETTINGS_SET", r1.get("result") or r1.get("error"), flush=True)
    except Exception as e:
        print("SETTINGS_SET err", e, flush=True)

    try:
        r2 = api(
            "MYMPD_API_PARTITION_SAVE",
            {
                "mpdStreamPort": 8000,
                "streamUri": "",
            },
        )
        print("PARTITION_SAVE", r2.get("result") or r2.get("error"), flush=True)
    except Exception as e:
        print("PARTITION_SAVE err", e, flush=True)

    # verify
    try:
        v = api("MYMPD_API_SETTINGS_GET")["result"]
        ws = v.get("webuiSettings") or {}
        part = v.get("partition") or {}
        print(
            "verify localPlayback=",
            ws.get("enableLocalPlayback"),
            "streamPort=",
            part.get("mpdStreamPort"),
            "mediaSession=",
            ws.get("mediaSession"),
            flush=True,
        )
    except Exception as e:
        print("verify err", e, flush=True)

    # stream via myMPD proxy
    try:
        req = urllib.request.Request(f"http://{HOST}:8081/stream/default")
        with urllib.request.urlopen(req, timeout=10) as r:
            print(
                "stream proxy",
                r.status,
                r.headers.get("content-type"),
                "len",
                r.headers.get("content-length"),
                flush=True,
            )
    except Exception as e:
        print("stream proxy", e, flush=True)

    print(
        f"""
DONE

Handy-Ton:
  1) http://{HOST}:8081/ im Handy-Browser oeffnen
  2) Unten Lautsprecher/AirPlay-Icon (lokale Wiedergabe) einschalten
  3) Sender/Musik starten — Ton kommt am Handy (Puffer bis ~30s)
  4) +/- am Handy = Handy-Lautstaerke (Media Session)

Spotify:
  Geraet sollte als "Traumuhr" erscheinen (gleiche WLAN, Spotify Premium).
  Falls nicht: Spotify-App neu starten / Geraete-Liste aktualisieren.
""",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
