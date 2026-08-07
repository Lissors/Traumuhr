#!/usr/bin/env python3
import os
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
text = (ROOT / "traumuhr" / "app.py").read_text(encoding="utf-8").replace("\r\n", "\n")
assert "apply_live_volume" in text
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
with sftp.file("/tmp/app.py", "w") as f:
    f.write(text)
sftp.close()
_, o, e = c.exec_command(
    "install -m 644 -o li -g li /tmp/app.py /home/li/Traumuhr_Raspberry/traumuhr/app.py; "
    "grep -c apply_live_volume /home/li/Traumuhr_Raspberry/traumuhr/app.py; "
    "pkill -f '[-]m traumuhr'; "
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; echo DONE",
    timeout=15,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
