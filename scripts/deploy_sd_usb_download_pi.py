#!/usr/bin/env python3
"""Deploy USB/SD download via Traumuhr /sd fileserver."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
files = {
    "/tmp/fileserver.py": (ROOT / "traumuhr" / "fileserver.py").read_text(encoding="utf-8"),
    "/tmp/web.py": (ROOT / "traumuhr" / "web.py").read_text(encoding="utf-8"),
}
assert "USB_MOUNT" in files["/tmp/fileserver.py"]
assert "64 * 1024" in files["/tmp/web.py"]

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
for remote, text in files.items():
    with sftp.file(remote, "w") as f:
        f.write(text.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/fileserver.py "$REPO/traumuhr/fileserver.py"
install -m 644 -o li -g li /tmp/web.py "$REPO/traumuhr/web.py"
# Traumuhr-Web neu laden, falls aktiv
if pgrep -af 'Traumuhr_Raspberry.*main.py|traumuhr/main.py|python3 -m traumuhr' >/dev/null 2>&1 \
   || pgrep -af 'traumuhr.web|from traumuhr' >/dev/null 2>&1; then
  :
fi
# Prozess der :8080 hält
PID=$(ss -lptn 'sport = :8080' 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -1 || true)
if [ -n "${PID:-}" ]; then
  kill "$PID" 2>/dev/null || true
  sleep 0.8
fi
# Wenn Traumuhr-App laufen soll: über Launch-Target
TARGET=/run/user/1000/traum-launch-target
CUR=
[ -f "$TARGET" ] && CUR=$(tr -d '\n\r' < "$TARGET" || true)
if [ "$CUR" = "traumuhr" ]; then
  export XDG_RUNTIME_DIR=/run/user/1000
  export WAYLAND_DISPLAY=wayland-0
  export DISPLAY=:0
  # Hub-Launcher neu anstoßen
  printf 'traumuhr\n' > "$TARGET"
  curl -s -m 2 -X POST http://127.0.0.1:8083/goto -H 'Content-Type: application/json' \
    -d '{"app":"traumuhr"}' >/dev/null || true
  sleep 2
fi
# Quick unit check (ohne Server)
cd "$REPO"
PYTHONPATH="$REPO" /usr/bin/python3 - <<'PY'
from traumuhr import fileserver
print("roots", [str(r) for r in fileserver._allowed_roots()])
r = fileserver.list_dir("/music")
print("music_ok", r.get("ok"), "names", [f["name"] for f in r.get("files", [])][:8])
r2 = fileserver.list_dir("/music/USB")
print("usb_ok", r2.get("ok"), "err", r2.get("err"), "n", len(r2.get("files") or []), "dir", r2.get("dir"))
if r2.get("ok") and r2.get("files"):
    f = next((x for x in r2["files"] if not x["dir"]), None)
    if f:
        p = r2["dir"].rstrip("/") + "/" + f["name"]
        fp = fileserver.resolve_file(p)
        print("sample", p, "size", fp.stat().st_size)
PY
echo port8080=$(ss -lptn 'sport = :8080' 2>/dev/null | head -2 || true)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
_, o, e = c.exec_command(f"echo {b64} | base64 -d | bash", timeout=45)
print(o.read().decode("utf-8", "replace"))
err = e.read().decode("utf-8", "replace")
if err.strip():
    print("ERR:", err)
c.close()
