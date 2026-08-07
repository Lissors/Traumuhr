#!/usr/bin/env python3
"""Disable Chromium translate bubble; hide cursor in kiosk/hub/myMPD."""
from __future__ import annotations
import os

import base64
import json
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    labwc_patch = (
        "from pathlib import Path\n"
        "p = Path('/home/li/.config/labwc/rc.xml')\n"
        "t = p.read_text(encoding='utf-8')\n"
        "snip = ('\\t<theme>\\n\\t\\t<cursor>\\n"
        "\\t\\t\\t<hideTimeout>1</hideTimeout>\\n"
        "\\t\\t</cursor>\\n\\t</theme>\\n')\n"
        "if '</openbox_config>' in t and 'hideTimeout' not in t:\n"
        "    t = t.replace('</openbox_config>', snip + '</openbox_config>')\n"
        "    p.write_text(t, encoding='utf-8')\n"
        "    print('labwc hideTimeout set')\n"
    )
    files = {
        "/tmp/session.py": (ROOT / "multimedia" / "session.py").read_text(encoding="utf-8"),
        "/tmp/menu.py": (ROOT / "hub" / "menu.py").read_text(encoding="utf-8"),
        "/tmp/mympd-custom.css": (ROOT / "multimedia" / "mympd-custom.css").read_text(
            encoding="utf-8"
        ),
        "/tmp/patch_labwc_cursor.py": labwc_patch,
    }
    for k in files:
        files[k] = files[k].replace("\r\n", "\n")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    sftp = c.open_sftp()
    for remote, text in files.items():
        with sftp.file(remote, "w") as f:
            f.write(text)
    sftp.close()

    remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/session.py "$REPO/multimedia/session.py"
install -m 644 -o li -g li /tmp/menu.py "$REPO/hub/menu.py"
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css

# Chromium prefs: Translate aus
PROF=/tmp/traum-chromium-mm/Default
mkdir -p "$PROF"
python3 - <<'PY'
import json
from pathlib import Path
p = Path("/tmp/traum-chromium-mm/Default/Preferences")
prefs = {}
if p.is_file():
    try:
        prefs = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        prefs = {}
prefs.setdefault("translate", {})["enabled"] = False
prefs.setdefault("browser", {})["enable_spellchecking"] = False
prefs.setdefault("intl", {})["accept_languages"] = "de-DE,de,en-US,en"
prefs["translate_blocked_languages"] = ["de", "en"]
p.write_text(json.dumps(prefs, separators=(",", ":")), encoding="utf-8")
print("prefs ok", p)
PY
chown -R li:li /tmp/traum-chromium-mm 2>/dev/null || true

# labwc: Cursor unsichtbar (leeres Theme + Size 1)
mkdir -p /home/li/.icons/traum-invisible/cursors
# 1x1 transparent cursor via python/PIL if available, else skip theme
python3 - <<'PY'
from pathlib import Path
try:
    from PIL import Image
except ImportError:
    raise SystemExit(0)
root = Path("/home/li/.icons/traum-invisible/cursors")
root.mkdir(parents=True, exist_ok=True)
# Write a minimal X11 cursor file is complex; use empty PNG + left_ptr as none via CSS/tk.
# Instead: set labwc hideCursorTimeout very low via rc snippet.
print("pil ok")
PY

# labwc environment: keep cursor tiny; CSS/tk hide the rest
ENVF=/home/li/.config/labwc/environment
mkdir -p /home/li/.config/labwc
grep -q 'XCURSOR_SIZE' "$ENVF" 2>/dev/null || echo 'XCURSOR_SIZE=1' >> "$ENVF"
sed -i 's/^XCURSOR_SIZE=.*/XCURSOR_SIZE=1/' "$ENVF" 2>/dev/null || true
# hide cursor quickly after idle (labwc)
RC=/home/li/.config/labwc/rc.xml
if [ -f "$RC" ] && ! grep -q 'hideTimeout' "$RC"; then
  python3 /tmp/patch_labwc_cursor.py
fi
chown -R li:li /home/li/.config/labwc /home/li/.icons 2>/dev/null || true

systemctl restart mympd
pkill -f traum-chromium-mm || true
# Hub neu laden nur wenn gewünscht — kill menu damit Autostart/respawn
pkill -f 'hub/menu.py' || true

echo -n 'css_cursor='; curl -s http://127.0.0.1:8081/custom.css | grep -c 'cursor: none' || true
echo
echo -n 'session_translate='; grep -c 'disable-translate' "$REPO/multimedia/session.py"
echo
echo DONE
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
    c.close()


if __name__ == "__main__":
    main()
