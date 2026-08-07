#!/usr/bin/env python3
import os
"""Validate/rebuild blank cursor on Pi; restart hub with theme."""
import base64
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE = r"""
set -euo pipefail
# rebuild with xcursorgen if available
which xcursorgen || apt-get install -y x11-apps 2>/dev/null || true
which xcursorgen || true

python3 - <<'PY'
import struct
from pathlib import Path

def make(size=32):
    magic = 0x72756358
    header_size = 16
    version = 65536
    ntoc = 1
    type_img = 0xFFFD0002
    subtype = size
    toc_pos = 28
    chunk_header = 16
    pixels = b"\x00" * (size * size * 4)
    chunk_body = struct.pack("<6I", size, size, size, 0, 0, 0) + pixels
    chunk = struct.pack("<4I", chunk_header, type_img, subtype, 1) + chunk_body
    return struct.pack("<4I", magic, header_size, version, ntoc) + struct.pack("<3I", type_img, subtype, toc_pos) + chunk

blob = make(32)
for theme in (Path("/home/li/.icons/traum-invisible"), Path("/usr/share/icons/traum-invisible")):
    cursors = theme / "cursors"
    cursors.mkdir(parents=True, exist_ok=True)
    # remove broken symlinks first
    for p in cursors.iterdir():
        p.unlink()
    (cursors / "left_ptr").write_bytes(blob)
    names = "arrow default pointer hand1 hand2 hand grab grabbing xterm ibeam text watch wait left_ptr_watch progress crosshair cross move fleur size_all sb_h_double_arrow sb_v_double_arrow col-resize row-resize ew-resize ns-resize not-allowed circle copy context-menu help question_arrow plus all-scroll cell up_arrow".split()
    for n in names:
        (cursors / n).symlink_to("left_ptr")
    (theme / "index.theme").write_text("[Icon Theme]\nName=traum-invisible\nComment=blank\nInherits=\n", encoding="utf-8")
    print(theme, "bytes", len(blob), "ok")
PY

# ensure env
for ENVF in /home/li/.config/labwc/environment /etc/xdg/labwc/environment; do
  mkdir -p "$(dirname "$ENVF")"
  touch "$ENVF"
  grep -q '^XCURSOR_THEME=' "$ENVF" || echo 'XCURSOR_THEME=traum-invisible' >> "$ENVF"
  grep -q '^XCURSOR_SIZE=' "$ENVF" || echo 'XCURSOR_SIZE=32' >> "$ENVF"
  sed -i 's/^XCURSOR_THEME=.*/XCURSOR_THEME=traum-invisible/' "$ENVF"
  sed -i 's/^XCURSOR_SIZE=.*/XCURSOR_SIZE=32/' "$ENVF"
done

# Can we load theme?
python3 - <<'PY'
try:
    import ctypes
    # just check file
    from pathlib import Path
    p = Path("/home/li/.icons/traum-invisible/cursors/left_ptr")
    data = p.read_bytes()
    assert data[:4] == b"Xcur", data[:4]
    print("magic ok", len(data))
except Exception as e:
    print("fail", e)
PY

# Restart hub only (labwc already has etc env; kill menu and respawn)
pkill -f 'hub/menu.py' || true
pkill -f 'multimedia/session.py' || true
pkill -f traum-chromium-mm || true
sleep 0.5
sudo -u li env \
  XDG_RUNTIME_DIR=/run/user/1000 \
  WAYLAND_DISPLAY=wayland-0 \
  XCURSOR_THEME=traum-invisible \
  XCURSOR_SIZE=32 \
  HUB_FULLSCREEN=1 \
  bash /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh >/tmp/traum-hub-restart.log 2>&1 &
sleep 2
MP=$(pgrep -n -f '/hub/menu.py' || true)
echo menu=$MP
if [ -n "$MP" ]; then
  # need to read as same user
  sudo -u li tr '\0' '\n' < /proc/$MP/environ | grep XCURSOR || echo STILL_NO
fi
# force labwc to reload by SIGHUP/reconfigure — then if needed restart labwc-pi session
labwc --reconfigure 2>/dev/null || true
# Hard: restart graphical session for user without full reboot
# kill labwc; lightdm should respawn
echo 'restart labwc session'
pkill -x labwc || true
sleep 3
ps -u li -o pid,cmd | grep -E 'labwc|menu' | grep -v grep || true
"""


def main() -> None:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
    b64 = base64.b64encode(REMOTE.encode()).decode()
    chan = c.get_transport().open_session()
    chan.get_pty()
    chan.settimeout(90)
    chan.exec_command(f"echo 'piin' | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
    out = b""
    while True:
        try:
            chunk = chan.recv(4096)
        except Exception:
            break
        if not chunk:
            break
        out += chunk
    print(out.decode("utf-8", "replace"))
    c.close()


if __name__ == "__main__":
    main()
