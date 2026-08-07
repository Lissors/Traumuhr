#!/usr/bin/env python3
"""Remove grayscale from myMPD album background filter."""
from __future__ import annotations

import base64
import json
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
# Farbe behalten, nur leicht abdunkeln
NEW_FILTER = "opacity(40%)"


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    filt = NEW_FILTER
    script = f"""
set -e
python3 << 'PY'
import json
from pathlib import Path
p = Path('/var/lib/mympd/state/webui_settings')
raw = p.read_text(encoding='utf-8').strip() if p.exists() else '{{}}'
try:
    data = json.loads(raw) if raw else {{}}
except Exception:
    data = {{}}
if not isinstance(data, dict):
    data = {{}}
old = data.get('bgCssFilter')
data['bgCssFilter'] = {filt!r}
data['bgCover'] = True
# compact JSON (myMPD style)
p.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
print('old', old)
print('new', data.get('bgCssFilter'))
PY
chown li:li /var/lib/mympd/state/webui_settings
systemctl restart mympd
sleep 2
curl -s http://127.0.0.1:8081/api/default -H 'Content-Type: application/json' \\
  -d '{{"jsonrpc":"2.0","id":1,"method":"MYMPD_API_SETTINGS_GET","params":{{}}}}' \\
  | python3 -c "import sys,json; w=json.load(sys.stdin)['result'].get('webuiSettings') or {{}}; print('api', w.get('bgCssFilter'))"
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    print("DONE — Hard-Reload / Multimedia neu oeffnen", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
