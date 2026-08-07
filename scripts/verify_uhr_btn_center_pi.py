#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
cmd = r"""
set -e
for f in uhr zeit live video sounds sd; do
  n=$(grep -c 'text-align: center' "/home/li/Traumuhr_Raspberry/traumuhr/webpages/${f}.html" || true)
  echo "file $f=$n"
done
echo "curl8080 uhr=$(curl -s http://127.0.0.1:8080/uhr | grep -c 'text-align: center' || true)"
echo "curl80 uhr=$(curl -s http://127.0.0.1/uhr | grep -c 'text-align: center' || true)"
echo "curl8080 video=$(curl -s http://127.0.0.1:8080/video | grep -c 'text-align: center' || true)"
"""
stdin, stdout, stderr = c.exec_command(cmd)
print(stdout.read().decode("utf-8", "replace"))
err = stderr.read().decode("utf-8", "replace")
if err.strip():
    print("ERR:", err)
c.close()
