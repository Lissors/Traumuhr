#!/usr/bin/env python3
"""Install invisible Xcursor theme + force labwc/hub/chromium to use it."""
from __future__ import annotations
import os

import base64
import struct
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Common cursor names — all point to blank left_ptr
CURSOR_NAMES = [
    "left_ptr",
    "arrow",
    "default",
    "pointer",
    "hand1",
    "hand2",
    "hand",
    "grab",
    "grabbing",
    "xterm",
    "ibeam",
    "text",
    "watch",
    "wait",
    "left_ptr_watch",
    "progress",
    "crosshair",
    "cross",
    "tcross",
    "move",
    "fleur",
    "size_all",
    "sb_h_double_arrow",
    "sb_v_double_arrow",
    "col-resize",
    "row-resize",
    "ew-resize",
    "ns-resize",
    "nesw-resize",
    "nwse-resize",
    "n-resize",
    "s-resize",
    "e-resize",
    "w-resize",
    "ne-resize",
    "nw-resize",
    "se-resize",
    "sw-resize",
    "not-allowed",
    "pirate",
    "circle",
    "dnd-none",
    "dnd-copy",
    "dnd-move",
    "dnd-link",
    "copy",
    "alias",
    "context-menu",
    "help",
    "question_arrow",
    "zoom-in",
    "zoom-out",
    "pencil",
    "plus",
    "all-scroll",
    "cell",
    "vertical-text",
    "up_arrow",
    "top_left_corner",
    "top_right_corner",
    "bottom_left_corner",
    "bottom_right_corner",
    "top_side",
    "bottom_side",
    "left_side",
    "right_side",
]


def make_blank_xcursor(sizes: tuple[int, ...] = (24, 32, 48)) -> bytes:
    """Minimal valid Xcursor: fully transparent ARGB images for several sizes.

    Body after chunk header is width,height,xhot,yhot,delay + pixels
    (nominal size comes from toc subtype, not the image body).
    """
    magic = 0x72756358  # 'Xcur'
    header_size = 16
    version = 65536
    type_img = 0xFFFD0002
    ntoc = len(sizes)
    file_hdr = struct.pack("<4I", magic, header_size, version, ntoc)
    # toc table starts at 16; each toc is 12 bytes
    toc_bytes = b""
    chunks = b""
    # first chunk starts after header + all toc entries
    pos = 16 + 12 * ntoc
    for size in sizes:
        toc_bytes += struct.pack("<3I", type_img, size, pos)
        pixels = b"\x00" * (size * size * 4)
        chunk_body = struct.pack("<5I", size, size, 0, 0, 0) + pixels
        chunk = struct.pack("<4I", 16, type_img, size, 1) + chunk_body
        chunks += chunk
        pos += len(chunk)
    return file_hdr + toc_bytes + chunks


def main() -> None:
    blank = make_blank_xcursor((24, 32, 48))
    # Upload blank cursor bytes + files
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    with sftp.file("/tmp/traum-blank.xcur", "wb") as f:
        f.write(blank)
    texts = {
        "/tmp/mympd-custom.css": (ROOT / "multimedia" / "mympd-custom.css").read_text(encoding="utf-8"),
        "/tmp/session.py": (ROOT / "multimedia" / "session.py").read_text(encoding="utf-8"),
        "/tmp/menu.py": (ROOT / "hub" / "menu.py").read_text(encoding="utf-8"),
        "/tmp/pi_kiosk.sh": (ROOT / "hub" / "pi_kiosk.sh").read_text(encoding="utf-8"),
    }
    for remote, text in texts.items():
        with sftp.file(remote, "w") as f:
            f.write(text.replace("\r\n", "\n"))
    sftp.close()

    names = " ".join(CURSOR_NAMES)
    remote = f"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
for THEME in /home/li/.icons/traum-invisible /home/li/.local/share/icons/traum-invisible /usr/share/icons/traum-invisible; do
  rm -rf "$THEME/cursors"
  mkdir -p "$THEME/cursors"
  install -m 644 /tmp/traum-blank.xcur "$THEME/cursors/left_ptr"
  for n in {names}; do
    [ "$n" = "left_ptr" ] && continue
    ln -sfn left_ptr "$THEME/cursors/$n"
  done
  cat > "$THEME/index.theme" <<'EOF'
[Icon Theme]
Name=traum-invisible
Comment=Fully transparent cursors for Traumuhr kiosk
Inherits=
EOF
done
THEME=/home/li/.icons/traum-invisible

# labwc env: force invisible theme (user + system)
for ENVF in /home/li/.config/labwc/environment /etc/xdg/labwc/environment; do
  mkdir -p "$(dirname "$ENVF")"
  touch "$ENVF"
  grep -q '^XCURSOR_THEME=' "$ENVF" 2>/dev/null || echo 'XCURSOR_THEME=traum-invisible' >> "$ENVF"
  grep -q '^XCURSOR_SIZE=' "$ENVF" 2>/dev/null || echo 'XCURSOR_SIZE=24' >> "$ENVF"
  sed -i 's/^XCURSOR_THEME=.*/XCURSOR_THEME=traum-invisible/' "$ENVF"
  sed -i 's/^XCURSOR_SIZE=.*/XCURSOR_SIZE=32/' "$ENVF"
done
mkdir -p /home/li/.config/environment.d
cat > /home/li/.config/environment.d/99-traum-cursor.conf <<'EOF'
XCURSOR_THEME=traum-invisible
XCURSOR_SIZE=32
EOF

# ensure hideTimeout stays tiny
RC=/home/li/.config/labwc/rc.xml
if [ -f "$RC" ] && ! grep -q 'hideTimeout' "$RC"; then
  python3 - <<'PY'
from pathlib import Path
p = Path("/home/li/.config/labwc/rc.xml")
t = p.read_text(encoding="utf-8")
snip = "\\t<theme>\\n\\t\\t<cursor>\\n\\t\\t\\t<hideTimeout>1</hideTimeout>\\n\\t\\t</cursor>\\n\\t</theme>\\n"
if "</openbox_config>" in t:
    t = t.replace("</openbox_config>", snip + "</openbox_config>")
    p.write_text(t, encoding="utf-8")
PY
fi

install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
install -m 644 -o li -g li /tmp/session.py "$REPO/multimedia/session.py"
install -m 644 -o li -g li /tmp/menu.py "$REPO/hub/menu.py"
install -m 755 -o li -g li /tmp/pi_kiosk.sh "$REPO/hub/pi_kiosk.sh"
chown -R li:li /home/li/.icons/traum-invisible /home/li/.config/labwc /home/li/.config/environment.d

export XCURSOR_THEME=traum-invisible
export XCURSOR_SIZE=24
# Apps mit altem Cursor weg, Hub mit Theme neu
pkill -f traum-chromium-mm || true
pkill -f 'multimedia/session.py' || true
pkill -f 'hub/menu.py' || true
labwc --reconfigure 2>/dev/null || true
sleep 0.4
# Wayland-Display ermitteln
WD=wayland-0
[ -S /run/user/1000/wayland-1 ] && WD=wayland-1
[ -S /run/user/1000/wayland-0 ] && WD=wayland-0
sudo -u li env \
  XDG_RUNTIME_DIR=/run/user/1000 \
  WAYLAND_DISPLAY="$WD" \
  XCURSOR_THEME=traum-invisible \
  XCURSOR_SIZE=24 \
  HUB_FULLSCREEN=1 \
  bash "$REPO/hub/pi_kiosk.sh" >/tmp/traum-hub-restart.log 2>&1 &
sleep 1.2
pgrep -af 'hub/menu.py|labwc' || true

echo '---ENV---'
cat /home/li/.config/labwc/environment
echo
echo -n 'cursors='; ls "$THEME/cursors" | wc -l
echo
echo -n 'blank_bytes='; wc -c < "$THEME/cursors/left_ptr"
echo
echo -n 'css_cursor='; curl -s http://127.0.0.1:8081/custom.css | grep -c 'cursor: none' || true
echo
file "$THEME/cursors/left_ptr" || true
# Compositor muss Env neu laden — kurzer Reboot
echo 'REBOOT in 2s for labwc cursor theme'
sleep 2
reboot
"""
    b64 = base64.b64encode(remote.encode()).decode()
    chan = c.get_transport().open_session()
    chan.get_pty()
    chan.settimeout(90)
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


if __name__ == "__main__":
    main()
