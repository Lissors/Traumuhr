"""Debug myMPD settings/API causing views undefined."""
from __future__ import annotations
import os

import base64
import json
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = "piin"


def main() -> None:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )

    def sh(cmd: str, timeout: int = 40) -> str:
        _, o, _ = c.exec_command(cmd, timeout=timeout, get_pty=True)
        out = o.read().decode("utf-8", "replace")
        print(out[-6000:] if len(out) > 6000 else out, flush=True)
        return out

    def sudo(cmd: str, timeout: int = 40) -> str:
        b64 = base64.b64encode(cmd.encode()).decode()
        return sh(
            f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
            timeout=timeout,
        )

    sudo(
        r"""
echo '=== navbar_icons ==='
for d in /var/lib/mympd/state /var/lib/private/mympd/state; do
  echo "-- $d"
  if [ -f "$d/navbar_icons" ]; then
    wc -c "$d/navbar_icons"
    head -c 400 "$d/navbar_icons"; echo
    python3 -c "import json; json.load(open('$d/navbar_icons'))" 2>&1 || echo JSON_BAD
  fi
done
echo '=== recent mympd log ==='
journalctl -u mympd -n 40 --no-pager
"""
    )

    sh(
        r"""
echo '=== homepage ==='
curl -sI http://127.0.0.1:8081/ | head -15
echo '=== try settings APIs ==='
# common myMPD endpoints
for url in \
  'http://127.0.0.1:8081/api/default' \
  'http://127.0.0.1:8081/api/' \
  'http://127.0.0.1:8081/index.html' \
  ; do
  echo "URL $url"
  curl -s -o /tmp/mympd_api.out -w 'code=%{http_code} len=%{size_download}\n' "$url" \
    -H 'Content-Type: application/json' \
    -d '{"jsonrpc":"2.0","id":0,"method":"MYMPD_API_SETTINGS_GET","params":{}}' || true
  head -c 400 /tmp/mympd_api.out; echo
done

# WS not easy; try GET with session cookie flow
curl -s 'http://127.0.0.1:8081/' | head -c 300; echo
# extract any settings bootstrap
curl -s 'http://127.0.0.1:8081/' | grep -oE 'settings[^<]{0,80}' | head -5
"""
    )
    c.close()


if __name__ == "__main__":
    main()
