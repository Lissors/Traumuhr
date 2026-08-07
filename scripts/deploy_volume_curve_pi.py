#!/usr/bin/env python3
"""Deploy single-layer multimedia volume: mpc = UI%, Pulse = 200% while >0."""
from __future__ import annotations
import os

import sys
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
install -m 755 /tmp/traum-volume-apply.sh /home/li/Traumuhr_Raspberry/scripts/_traum-volume-apply.sh
install -m 755 /tmp/traum-volume-sync.sh /home/li/Traumuhr_Raspberry/scripts/_traum-volume-sync.sh

# Connect start level 60%; phone keys via --volume-ctrl log (softvol range 0)
CONF=/etc/raspotify/conf
mkdir -p "$(dirname "$CONF")"
touch "$CONF"
sed -i 's/^#\?LIBRESPOT_INITIAL_VOLUME=.*/LIBRESPOT_INITIAL_VOLUME=60/' "$CONF"
grep -q '^LIBRESPOT_INITIAL_VOLUME=' "$CONF" || echo 'LIBRESPOT_INITIAL_VOLUME=60' >> "$CONF"

ENVU='XDG_RUNTIME_DIR=/run/user/1000 PULSE_SERVER=unix:/run/user/1000/pulse/native DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus'

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user stop raspotify.service || true
sleep 1

python3 - <<'PY'
from pathlib import Path
p = Path("/var/lib/raspotify/volume")
val = 60 * 65535 // 100
p.write_text(str(val), encoding="ascii")
print("wrote_volume_ascii", p.read_text(encoding="ascii").strip(), "pct", val * 100 // 65535)
PY
chown li:li /var/lib/raspotify/volume /var/lib/raspotify/onevent.sh

# Drop broken curve state/flag from previous umbau
rm -f /run/user/1000/traum-ui-volume /run/user/1000/traum-volume-internal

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
echo -n 'apply_mode='; grep -E '200%|volume 100|v \* 200|sqrt' /usr/local/bin/traum-volume-apply.sh | head -8; echo
if grep -q 'mpc --quiet volume 100' /usr/local/bin/traum-volume-apply.sh; then
  echo 'FAIL: still forces mpc 100' >&2
  exit 1
fi
if grep -q 'sqrt' /usr/local/bin/traum-volume-apply.sh; then
  echo 'FAIL: sqrt curve still present' >&2
  exit 1
fi
if grep -q 'v \* 200' /usr/local/bin/traum-volume-apply.sh; then
  echo 'FAIL: linear ×2 map still present' >&2
  exit 1
fi
if ! grep -q '200%' /usr/local/bin/traum-volume-apply.sh; then
  echo 'FAIL: fixed 200% headroom missing' >&2
  exit 1
fi

pulse_pct() {
  runuser -u li -- env $ENVU bash -c 'pactl get-sink-volume @DEFAULT_SINK@' | head -1 | sed -n 's/.*\/ *\([0-9][0-9]*\)%.*/\1/p' | head -1
}
mpc_pct() {
  runuser -u li -- mpc volume | sed -n 's/.*volume: *\([0-9][0-9]*\).*/\1/p' | head -1
}
pulse_muted() {
  runuser -u li -- env $ENVU bash -c 'pactl get-sink-mute @DEFAULT_SINK@' | awk '{print $2}'
}

# --- UI 20 via mpc: must STAY at 20, Pulse 200 ---
runuser -u li -- env $ENVU mpc volume 20
sleep 1.0
m20=$(mpc_pct)
p20=$(pulse_pct)
echo "ui20 mpc=${m20} pulse=${p20}"
if [[ "${m20:-}" != "20" ]]; then
  echo "FAIL: mpc should stay 20, got ${m20}" >&2
  exit 1
fi
if [[ "${p20:-0}" -lt 195 ]]; then
  echo "FAIL: UI20 Pulse expected 200, got ${p20}" >&2
  exit 1
fi
echo ui20_ok

# --- UI 40: louder via mpc only; Pulse still 200 ---
runuser -u li -- env $ENVU mpc volume 40
sleep 1.0
m40=$(mpc_pct)
p40=$(pulse_pct)
echo "ui40 mpc=${m40} pulse=${p40}"
if [[ "${m40:-}" != "40" ]]; then
  echo "FAIL: mpc should stay 40, got ${m40}" >&2
  exit 1
fi
if [[ "${p40:-0}" -lt 195 ]]; then
  echo "FAIL: UI40 Pulse expected 200, got ${p40}" >&2
  exit 1
fi
echo ui40_ok

# --- UI 100: Pulse 200, mpc stays 100 ---
runuser -u li -- env $ENVU mpc volume 100
sleep 1.0
m100=$(mpc_pct)
p100=$(pulse_pct)
echo "ui100 mpc=${m100} pulse=${p100}"
if [[ "${m100:-}" != "100" ]]; then
  echo "FAIL: mpc 100 got ${m100}" >&2
  exit 1
fi
if [[ "${p100:-0}" -lt 195 ]]; then
  echo "FAIL: UI100 Pulse expected 200, got ${p100}" >&2
  exit 1
fi
echo ui100_ok

# --- UI 0: mute / Pulse 0 ---
runuser -u li -- env $ENVU mpc volume 0
sleep 1.0
m0=$(mpc_pct)
p0=$(pulse_pct)
mute0=$(pulse_muted)
echo "ui0 mpc=${m0} pulse=${p0} mute=${mute0}"
if [[ "${m0:-}" != "0" ]]; then
  echo "FAIL: mpc should stay 0, got ${m0}" >&2
  exit 1
fi
if [[ "${p0:-0}" -gt 5 ]]; then
  echo "FAIL: UI0 Pulse expected ~0, got ${p0}" >&2
  exit 1
fi
if [[ "${mute0}" != "yes" ]]; then
  echo "FAIL: UI0 should be muted, got ${mute0}" >&2
  exit 1
fi
echo ui0_ok

# --- Connect start 60% → mpc 60, Pulse 200 ---
runuser -u li -- env $ENVU PLAYER_EVENT=session_connected /var/lib/raspotify/onevent.sh || true
sleep 0.6
m60=$(mpc_pct)
p60=$(pulse_pct)
echo "connect60 mpc=${m60} pulse=${p60}"
if [[ "${m60:-}" != "60" ]]; then
  echo "FAIL: connect60 mpc expected 60, got ${m60}" >&2
  exit 1
fi
if [[ "${p60:-0}" -lt 195 ]]; then
  echo "FAIL: connect60 Pulse expected 200, got ${p60}" >&2
  exit 1
fi
echo connect60_ok

# Phone key ~80% after hold window → mpc 80, Pulse still 200
sleep 2.2
runuser -u li -- env $ENVU PLAYER_EVENT=volume_changed VOLUME=52428 /var/lib/raspotify/onevent.sh || true
sleep 0.5
m80=$(mpc_pct)
p80=$(pulse_pct)
echo "vol80 mpc=${m80} pulse=${p80}"
if [[ "${m80:-}" != "80" ]]; then
  echo "FAIL: vol80 mpc expected 80, got ${m80}" >&2
  exit 1
fi
if [[ "${p80:-0}" -lt 195 ]]; then
  echo "FAIL: vol80 Pulse expected 200, got ${p80}" >&2
  exit 1
fi
echo vol80_ok

# Leave at mid for listening
runuser -u li -- env $ENVU mpc volume 40
sleep 0.5
echo -n 'final mpc='; runuser -u li -- mpc volume
echo -n 'final pulse='; runuser -u li -- env $ENVU bash -c 'pactl get-sink-volume @DEFAULT_SINK@' | head -1
echo '--- log ---'
tail -6 /tmp/traum-spotify-vol.log || true
echo DONE
"""

b64 = __import__("base64").b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.settimeout(120)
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
text = out.decode("utf-8", "replace")
print(text, flush=True)
if "DONE" not in text or "FAIL:" in text:
    c.close()
    raise SystemExit(1)
c.close()
print("deploy_ok")
