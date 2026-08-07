#!/usr/bin/env python3
import base64
import json
import os
import sys
import urllib.request

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")


def api(method, params=None):
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    r = api("MYMPD_API_SETTINGS_GET")["result"]
    w = r.get("webuiSettings") or {}
    print("webuiSettings:", json.dumps(w, indent=2, ensure_ascii=False))
    for k in sorted(w):
        if "start" in k.lower() or "home" in k.lower() or "view" in k.lower():
            print(k, w[k])

    # home list
    for method in (
        "MYMPD_API_HOME_LIST",
        "MYMPD_API_HOME_ICON_LIST",
        "MYMPD_API_HOME_WIDGET_LIST",
    ):
        try:
            x = api(method)
            print(method, json.dumps(x, ensure_ascii=False)[:1500])
        except Exception as e:
            print(method, e)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=15,
        allow_agent=False, look_for_keys=False,
    )
    script = "cat /var/lib/mympd/state/home_list; echo; cat /var/lib/mympd/state/webui_settings"
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=30,
        get_pty=True,
    )
    print("=== STATE ===")
    print(o.read().decode("utf-8", "replace")[:5000])
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
