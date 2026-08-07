#!/usr/bin/env python3
"""Deploy Spotify Connect start@60% + phone keys → Pulse sqrt curve (softvol range 0).

Prefer scripts/deploy_volume_curve_pi.py for full curve verification.
"""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)


def put(remote: str, local: Path) -> None:
    text = local.read_text(encoding="utf-8").replace("\r\n", "\n")
    with c.open_sftp() as sftp:
        with sftp.file(remote, "w") as f:
            f.write(text)


def run(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    if out:
        print(out)
    return out


for rel in (
    "multimedia/spotify_onevent.sh",
    "multimedia/traum-raspotify.sh",
    "scripts/_traum-volume-apply.sh",
    "scripts/_traum-volume-sync.sh",
):
    assert (ROOT / rel).is_file(), rel

put("/tmp/spotify_onevent.sh", ROOT / "multimedia" / "spotify_onevent.sh")
put("/tmp/traum-raspotify.sh", ROOT / "multimedia" / "traum-raspotify.sh")
put("/tmp/traum-volume-apply.sh", ROOT / "scripts" / "_traum-volume-apply.sh")
put("/tmp/traum-volume-sync.sh", ROOT / "scripts" / "_traum-volume-sync.sh")
print("put ok")

remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 755 -o li -g li /tmp/spotify_onevent.sh "$MM/spotify_onevent.sh"
install -m 755 -o li -g li /tmp/spotify_onevent.sh /var/lib/raspotify/onevent.sh
install -m 755 -o li -g li /tmp/traum-raspotify.sh "$MM/traum-raspotify.sh"
install -m 755 -o li -g li /tmp/traum-raspotify.sh /usr/local/bin/traum-raspotify.sh
install -m 755 /tmp/traum-volume-apply.sh /usr/local/bin/traum-volume-apply.sh
install -m 755 /tmp/traum-volume-sync.sh /usr/local/bin/traum-volume-sync.sh

# Connect start level 60%; phone keys via --volume-ctrl log (softvol range 0 = no PCM stack)
CONF=/etc/raspotify/conf
mkdir -p "$(dirname "$CONF")"
touch "$CONF"
sed -i 's/^#\?LIBRESPOT_INITIAL_VOLUME=.*/LIBRESPOT_INITIAL_VOLUME=60/' "$CONF"
grep -q '^LIBRESPOT_INITIAL_VOLUME=' "$CONF" || echo 'LIBRESPOT_INITIAL_VOLUME=60' >> "$CONF"

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user stop raspotify.service || true
sleep 1

# Persist softvol cache at 60% (ASCII 0..65535) so Connect reports ~60 after restart
python3 - <<'PY'
from pathlib import Path
p = Path("/var/lib/raspotify/volume")
val = 60 * 65535 // 100
p.write_text(str(val), encoding="ascii")
print("wrote_volume_ascii", p.read_text(encoding="ascii").strip(), "pct", val * 100 // 65535)
PY
chown li:li /var/lib/raspotify/volume /var/lib/raspotify/onevent.sh

rm -f /tmp/traum-spotify-vol.log
touch /tmp/traum-spotify-vol.log
chmod 666 /tmp/traum-spotify-vol.log

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user enable --now traum-volume-sync.service
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traum-volume-sync.service
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user start raspotify.service
sleep 2

echo -n 'raspotify='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active raspotify.service; echo
echo -n 'sync='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active traum-volume-sync.service; echo
echo -n 'cmdline='; tr '\0' ' ' < /proc/$(pgrep -n librespot)/cmdline; echo
echo -n 'initial_vol='; grep LIBRESPOT_INITIAL_VOLUME /etc/raspotify/conf; echo
echo -n 'volume_file='; python3 -c "v=int(open('/var/lib/raspotify/volume').read().strip()); print(v, 'pct', v*100//65535)"; echo
grep -nE 'volume_changed|apply_ui_volume 60|volume-ctrl|volume-range' \
  /var/lib/raspotify/onevent.sh /usr/local/bin/traum-raspotify.sh | head -20
# Must NOT be fixed — phone HW keys need Connect volume steps
tr '\0' '\n' < /proc/$(pgrep -n librespot)/cmdline | grep -E 'volume-ctrl|volume-range|initial-volume' || true
if tr '\0' ' ' < /proc/$(pgrep -n librespot)/cmdline | grep -q 'volume-ctrl fixed'; then
  echo 'FAIL: volume-ctrl still fixed' >&2
  exit 1
fi
if ! tr '\0' ' ' < /proc/$(pgrep -n librespot)/cmdline | grep -q 'volume-ctrl log'; then
  echo 'FAIL: volume-ctrl log missing' >&2
  exit 1
fi

# Simulate connect start + phone volume up (no real Spotify session needed)
# Curve: Pulse% = 200 * sqrt(UI/100); mpc PCM forced to 100 (single layer).
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  PULSE_SERVER=unix:/run/user/1000/pulse/native \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  PLAYER_EVENT=session_connected /var/lib/raspotify/onevent.sh || true
sleep 0.4
echo -n 'after_connect state='; runuser -u li -- cat /run/user/1000/traum-ui-volume; echo
echo -n 'after_connect mpc='; runuser -u li -- mpc volume
echo -n 'after_connect sink='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  PULSE_SERVER=unix:/run/user/1000/pulse/native pactl get-sink-volume @DEFAULT_SINK@ | head -1
# After start-hold (~2s), phone volume must raise above connect-60 (~155% Pulse)
sleep 2.2
# ~80% Spotify → UI 80 → Pulse ~179%
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  PULSE_SERVER=unix:/run/user/1000/pulse/native \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  PLAYER_EVENT=volume_changed VOLUME=52428 /var/lib/raspotify/onevent.sh || true
sleep 0.4
echo -n 'after_vol80 state='; runuser -u li -- cat /run/user/1000/traum-ui-volume; echo
echo -n 'after_vol80 mpc='; runuser -u li -- mpc volume
echo -n 'after_vol80 sink='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  PULSE_SERVER=unix:/run/user/1000/pulse/native pactl get-sink-volume @DEFAULT_SINK@ | head -1
# ~100% Spotify → UI 100 → Pulse 200%
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  PULSE_SERVER=unix:/run/user/1000/pulse/native \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  PLAYER_EVENT=volume_changed VOLUME=65535 /var/lib/raspotify/onevent.sh || true
sleep 0.3
echo -n 'after_vol100 state='; runuser -u li -- cat /run/user/1000/traum-ui-volume; echo
echo -n 'after_vol100 mpc='; runuser -u li -- mpc volume
echo -n 'after_vol100 sink='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  PULSE_SERVER=unix:/run/user/1000/pulse/native pactl get-sink-volume @DEFAULT_SINK@ | head -1
echo '--- log ---'
tail -5 /tmp/traum-spotify-vol.log || true
echo DONE
"""

b64 = __import__("base64").b64encode(remote.encode()).decode()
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
c.close()
