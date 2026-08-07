#!/usr/bin/env python3
"""Kill traum-web by PID, restart, verify preview IPC."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "traumuhr" / "preview.py").read_text(encoding="utf-8").replace("\r\n", "\n")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
with sftp.file("/tmp/preview.py", "w") as f:
    f.write(src)
sftp.close()


def run(cmd: str, t: int = 60) -> tuple[int, str]:
    print("===", cmd[:160])
    _, o, e = c.exec_command(cmd, timeout=t)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    code = o.channel.recv_exit_status()
    text = (out + (("\n" + err) if err else "")).rstrip()
    if text:
        print(text[:2500])
    print("exit", code)
    return code, text


run(
    "install -m 644 -o li -g li /tmp/preview.py "
    "/home/li/Traumuhr_Raspberry/traumuhr/preview.py"
)

# Kill by exact cmdline / port holder — avoid pkill self-match
run(
    r"""
python3 - <<'PY'
import os, signal, time, subprocess
repo = "/home/li/Traumuhr_Raspberry/traumuhr/run_web.py"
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
print("killed", killed)
time.sleep(0.8)
# if still listening on 8080
import socket
s = socket.socket(); s.settimeout(0.3)
busy = s.connect_ex(("127.0.0.1", 8080)) == 0
s.close()
print("port8080_busy", busy)
if busy:
    out = subprocess.check_output(["ss", "-lptn"], text=True, errors="replace")
    for line in out.splitlines():
        if ":8080" in line:
            print(line)
            import re
            m = re.search(r"pid=(\d+)", line)
            if m:
                os.kill(int(m.group(1)), signal.SIGKILL)
                print("sigkill", m.group(1))
    time.sleep(0.5)
PY
"""
)

run(
    "sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 "
    "PYTHONPATH=/home/li/Traumuhr_Raspberry "
    "bash -lc 'nohup /usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
    ">/tmp/traum-web.log 2>&1 & echo started'"
)
time.sleep(1.2)
run("pgrep -af run_web.py || echo NONE")
run("ss -ltnp | grep 8080 || echo no8080")

# Ensure display running with new preview.py
run(
    r"""
python3 - <<'PY'
import os, signal
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode()
    except OSError:
        continue
    # display module only
    if " -m traumuhr" in cmd or cmd.rstrip().endswith("-m traumuhr"):
        if "run_web" not in cmd:
            os.kill(int(pid), signal.SIGTERM)
            print("killed display", pid)
PY
"""
)
time.sleep(0.6)
run(
    "curl -sS -m 8 -X POST http://127.0.0.1:8083/goto "
    "-H 'Content-Type: application/json' "
    "-d '{\"app\":\"traumuhr\"}'"
)
print("wait for display…")
time.sleep(7)
run(r"pgrep -af 'python3 -m traumuhr' || echo NONE")

# mark view + wait for publish
run(
    "curl -sS -o /tmp/p1.jpg -w 'try1:%{http_code} bytes=%{size_download}\\n' "
    "--max-time 2 http://127.0.0.1:8080/api/preview.jpg || true; "
    "sleep 2.5; "
    "curl -sS -o /tmp/p2.jpg -w 'try2:%{http_code} bytes=%{size_download}\\n' "
    "--max-time 3 http://127.0.0.1:8080/api/preview.jpg || true; "
    "file /tmp/p2.jpg; "
    "ls -la /home/li/Traumuhr_Raspberry/assets/preview* 2>/dev/null || echo no_preview_files; "
    "tail -20 /tmp/traum-web.log 2>/dev/null || true"
)

# short mjpeg sample
run(
    "python3 - <<'PY'\n"
    "import urllib.request\n"
    "req=urllib.request.urlopen('http://127.0.0.1:8080/api/preview.mjpeg', timeout=4)\n"
    "data=req.read(400)\n"
    "print('mjpeg_bytes', len(data), 'head', data[:60])\n"
    "PY"
)

c.close()
print("DONE")
