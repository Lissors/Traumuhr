#!/usr/bin/env python3
import os
import base64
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
remote = r"""
cd /home/li/Traumuhr_Raspberry
PYTHONPATH=/home/li/Traumuhr_Raspberry /usr/bin/python3 - <<'PY'
from traumuhr import fileserver

def find_file(rel, depth=0):
    if depth > 4:
        return None
    r = fileserver.list_dir(rel)
    if not r.get("ok"):
        return None
    for f in r.get("files") or []:
        p = (r["dir"].rstrip("/") + "/" + f["name"]) if r["dir"] != "/" else "/" + f["name"]
        if not f["dir"]:
            return p, f["size"]
        hit = find_file(p, depth + 1)
        if hit:
            return hit
    return None

hit = find_file("/music/USB")
print("hit", hit)
if hit:
    fp = fileserver.resolve_file(hit[0])
    print("resolve_ok", fp.is_file(), fp)
PY
"""
b64 = base64.b64encode(remote.encode()).decode()
_, o, e = c.exec_command(f"echo {b64} | base64 -d | bash", timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
