#!/usr/bin/env python3
import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=15,
    allow_agent=False,
    look_for_keys=False,
)


def run(cmd: str) -> None:
    print("===", cmd[:120])
    _, o, e = c.exec_command(cmd, timeout=40)
    print(o.read().decode("utf-8", "replace")[:1500])
    err = e.read().decode("utf-8", "replace")
    if err:
        print("ERR", err[:300])
    print("exit", o.channel.recv_exit_status())


run(
    """python3 - <<'PY'
import os, signal
for pid in os.listdir('/proc'):
    if not pid.isdigit():
        continue
    try:
        cmd = open(f'/proc/{pid}/cmdline', 'rb').read().replace(b'\\0', b' ').decode()
    except OSError:
        continue
    if (' -m traumuhr' in cmd or cmd.rstrip().endswith('-m traumuhr')) and 'run_web' not in cmd:
        os.kill(int(pid), signal.SIGTERM)
        print('killed', pid)
PY"""
)
time.sleep(0.8)
run(
    "curl -sS -m 8 -X POST http://127.0.0.1:8083/goto "
    "-H 'Content-Type: application/json' "
    "-d '{\"app\":\"traumuhr\"}'"
)
time.sleep(5)
run("pgrep -af 'python3 -m traumuhr' || echo NONE")
c.close()
print("DONE")
