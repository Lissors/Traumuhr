#!/usr/bin/env python3
"""Deploy alarm ntfy IPC + 10min auto-stop (stepwise)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
files = {
    "web.py": (ROOT / "traumuhr" / "web.py").read_text(encoding="utf-8").replace("\r\n", "\n"),
    "chime.py": (ROOT / "traumuhr" / "chime.py").read_text(encoding="utf-8").replace("\r\n", "\n"),
}
assert 'request_cmd("alarmStop")' in files["web.py"]
assert "_ALARM_MAX_RING_S" in files["chime.py"]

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
for name, text in files.items():
    with sftp.file(f"/tmp/{name}", "w") as f:
        f.write(text)
sftp.close()
print("uploaded")


def run(cmd: str, t: int = 60) -> str:
    print("===", cmd[:140])
    _, o, e = c.exec_command(cmd, timeout=t)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    code = o.channel.recv_exit_status()
    text = (out + (("\n" + err) if err else "")).rstrip()
    if text:
        print(text[:2500])
    print("exit", code)
    return text


run(
    "install -m 644 -o li -g li /tmp/web.py /home/li/Traumuhr_Raspberry/traumuhr/web.py && "
    "install -m 644 -o li -g li /tmp/chime.py /home/li/Traumuhr_Raspberry/traumuhr/chime.py && "
    "grep -c request_cmd.alarmStop /home/li/Traumuhr_Raspberry/traumuhr/web.py && "
    "grep -c _ALARM_MAX_RING_S /home/li/Traumuhr_Raspberry/traumuhr/chime.py"
)

run(
    r"""
python3 - <<'PY'
import os, signal, time, subprocess, re, socket
killed=[]
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        cmd=open(f"/proc/{pid}/cmdline","rb").read().replace(b"\0",b" ").decode()
    except OSError:
        continue
    if "run_web.py" in cmd and "python" in cmd:
        try:
            os.kill(int(pid), signal.SIGTERM)
            killed.append(pid)
        except OSError:
            pass
print("web_term", killed)
time.sleep(0.8)
s=socket.socket(); s.settimeout(0.3)
busy=s.connect_ex(("127.0.0.1",8080))==0
s.close()
if busy:
    out=subprocess.check_output(["ss","-lptn"], text=True, errors="replace")
    for line in out.splitlines():
        if ":8080" not in line: continue
        m=re.search(r"pid=(\d+)", line)
        if m:
            try:
                os.kill(int(m.group(1)), signal.SIGKILL)
                print("web_kill", m.group(1))
            except OSError:
                pass
    time.sleep(0.4)
disp=[]
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        cmd=open(f"/proc/{pid}/cmdline","rb").read().replace(b"\0",b" ").decode()
    except OSError:
        continue
    if (" -m traumuhr" in cmd or cmd.rstrip().endswith("-m traumuhr")) and "run_web" not in cmd:
        try:
            os.kill(int(pid), signal.SIGTERM)
            disp.append(pid)
        except OSError:
            pass
print("display_term", disp)
PY
"""
)

run(
    "sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 PYTHONPATH=/home/li/Traumuhr_Raspberry "
    "bash -lc 'nohup /usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
    ">/tmp/traum-web.log 2>&1 & echo started'"
)
time.sleep(1.2)
run("pgrep -af run_web.py || echo NONE")
run(
    "curl -sS -m 8 -X POST http://127.0.0.1:8083/goto "
    "-H 'Content-Type: application/json' -d '{\"app\":\"traumuhr\"}'"
)
time.sleep(5)
run("pgrep -af 'python3 -m traumuhr' || echo NONE")

# Verify IPC write: stop display from eating cmd by writing while checking API
# Better: inspect source + POST returns 200 + write request_cmd path exists
out = run(
    "curl -sS -m 3 -o /dev/null -w 'stop:%{http_code}\\n' -X POST "
    "'http://127.0.0.1:8080/api/alarmAction?cmd=stop'; "
    "curl -sS -m 3 -o /dev/null -w 'snooze:%{http_code}\\n' -X POST "
    "'http://127.0.0.1:8080/api/alarmAction?cmd=snooze'; "
    "python3 - <<'PY'\n"
    "from pathlib import Path\n"
    "import time\n"
    "p=Path('/home/li/Traumuhr_Raspberry/assets/alarm_cmd.txt')\n"
    "# write via API again and poll briefly\n"
    "import urllib.request\n"
    "urllib.request.urlopen(urllib.request.Request("
    "'http://127.0.0.1:8080/api/alarmAction?cmd=alarmStop_probe'.replace('alarmStop_probe','stop'),"
    " method='POST'), timeout=3).read()\n"
    "seen=False\n"
    "for _ in range(20):\n"
    "  if p.is_file():\n"
    "    print('ipc_seen', p.read_text().strip()); seen=True; break\n"
    "  time.sleep(0.05)\n"
    "print('ipc_poll', 'ok' if seen else 'taken_or_missing')\n"
    "PY"
)

c.close()
if "stop:200" not in out or "snooze:200" not in out:
    raise SystemExit("alarmAction HTTP not OK")
print("DONE")
