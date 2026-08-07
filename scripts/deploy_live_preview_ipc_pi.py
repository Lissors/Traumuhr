#!/usr/bin/env python3
"""Fix Live-Preview: JPEG/Viewer-IPC über Dateien (Display ≠ traum-web)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
preview_src = (ROOT / "traumuhr" / "preview.py").read_text(encoding="utf-8")
assert "preview_view" in preview_src
assert "_write_jpeg" in preview_src

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
with sftp.file("/tmp/preview.py", "w") as f:
    f.write(preview_src.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/preview.py "$REPO/traumuhr/preview.py"

python3 - <<'PY'
import os, signal, time, subprocess, re, socket
killed = []
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode()
    except OSError:
        continue
    if "run_web.py" in cmd and "python" in cmd:
        os.kill(int(pid), signal.SIGTERM)
        killed.append(pid)
print("web_term", killed)
time.sleep(0.7)
s = socket.socket(); s.settimeout(0.3)
busy = s.connect_ex(("127.0.0.1", 8080)) == 0
s.close()
if busy:
    out = subprocess.check_output(["ss", "-lptn"], text=True, errors="replace")
    for line in out.splitlines():
        if ":8080" not in line:
            continue
        m = re.search(r"pid=(\d+)", line)
        if m:
            os.kill(int(m.group(1)), signal.SIGKILL)
            print("web_kill", m.group(1))
    time.sleep(0.4)

disp = []
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode()
    except OSError:
        continue
    if (" -m traumuhr" in cmd or cmd.rstrip().endswith("-m traumuhr")) and "run_web" not in cmd:
        os.kill(int(pid), signal.SIGTERM)
        disp.append(pid)
print("display_term", disp)
PY

sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 PYTHONPATH="$REPO" \
  bash -lc "nohup /usr/bin/python3 '$REPO/traumuhr/run_web.py' >/tmp/traum-web.log 2>&1 &"
sleep 1
curl -sS -m 8 -X POST http://127.0.0.1:8083/goto \
  -H 'Content-Type: application/json' \
  -d '{"app":"traumuhr"}'
echo
sleep 6
echo web=$(pgrep -af 'traumuhr/run_web.py' | head -1 || echo NONE)
echo display=$(pgrep -af 'python3 -m traumuhr' | head -1 || echo NONE)

curl -sS -o /dev/null -m 2 http://127.0.0.1:8080/api/preview.jpg || true
sleep 2
curl -sS -o /tmp/p.jpg -w 'jpg:%{http_code} bytes=%{size_download}\n' --max-time 3 \
  http://127.0.0.1:8080/api/preview.jpg
file /tmp/p.jpg
ls -la "$REPO/assets/preview"* 2>/dev/null || true
"""
_, o, e = c.exec_command(remote, timeout=90)
out = o.read().decode("utf-8", "replace")
err = e.read().decode("utf-8", "replace")
print(out)
if err:
    print("ERR", err[:800])
code = o.channel.recv_exit_status()
c.close()
if code != 0:
    raise SystemExit(f"remote failed: {code}")
if "jpg:200" not in out:
    raise SystemExit("preview not OK")
print("OK")
