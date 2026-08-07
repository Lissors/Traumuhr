#!/usr/bin/env python3
"""Find which part of custom.js makes myMPD serve empty body."""
from __future__ import annotations
import os

import base64
import time
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"

js = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8")
js = js.replace("\r\n", "\n").replace("\r", "\n")
lines = js.split("\n")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

SETUP = r"""
set -e
systemctl reset-failed mympd || true
"""
b64s = base64.b64encode(SETUP.encode()).decode()
_, o, _ = c.exec_command(
    f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64s} | base64 -d | bash'",
    timeout=30,
    get_pty=True,
)
print("reset", o.read().decode("utf-8", "replace")[:200], flush=True)


def serve(content: str, tag: str) -> int:
    sftp = c.open_sftp()
    with sftp.file("/tmp/probe.js", "w") as f:
        f.write(content)
    sftp.close()
    remote = r"""
set -e
install -m 644 -o li -g li /tmp/probe.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/probe.js /var/lib/mympd/config/custom_js
systemctl reset-failed mympd || true
systemctl restart mympd
sleep 2
echo -n SERVED
curl -s http://127.0.0.1:8081/custom.js | wc -c
"""
    b64 = base64.b64encode(remote.encode()).decode()
    _, o2, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    out = o2.read().decode("utf-8", "replace")
    n = -1
    if "SERVED" in out:
        try:
            n = int(out.split("SERVED", 1)[1].strip().split()[0])
        except Exception:
            n = -1
    print(f"{tag}: local={len(content)} served={n}", flush=True)
    time.sleep(0.3)
    return n


# test prefixes by line count
for nlines in (80, 120, 160, 200, 240, 280, 320, len(lines)):
    content = "\n".join(lines[:nlines]) + "\n"
    # keep syntactically ok-ish: if cut mid-function, wrap not needed for serve test
    serve(content, f"first_{nlines}")

# test without ensureCss / serviceWorker bits
stripped = js
for bad in (
    "caches",
    "serviceWorker",
    "sessionStorage",
    "location.reload",
    "navigator.serviceWorker",
):
    if bad in stripped:
        print("contains", bad)

# remove ensureCss entirely
import re

no_bust = re.sub(
    r"async function ensureCss\(\) \{.*?\n  \}",
    "async function ensureCss() { bustDone = true; }",
    js,
    count=1,
    flags=re.S,
)
serve(no_bust, "no_ensureCss")

# remove MutationObserver
no_mo = js.replace("MutationObserver", "NullObserver").replace(
    "new NullObserver", "({observe:function(){}})"
)
# simpler: delete mo block
no_mo2 = re.sub(
    r"try \{\n      var mo = new MutationObserver[\s\S]*?\} catch \(e\) \{\}",
    "try {} catch (e) {}",
    js,
    count=1,
)
serve(no_mo2, "no_mo")

c.close()
