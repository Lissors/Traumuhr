#!/usr/bin/env python3
import os
import sys
import urllib.parse
import urllib.request

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
uri = "https://breakz-2012-high.rautemusik.fm/?ref=radiobrowser-top100-clubcharts"
enc = urllib.parse.quote(uri, safe="")
for path in (
    f("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/albumart-large?offset=0&uri={enc}"),
    f("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/albumart?offset=0&uri={enc}"),
):
    try:
        req = urllib.request.Request(path, method="GET")
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read(64)
            print(path[:80], "status", r.status, "ctype", r.headers.get("content-type"), "len", r.headers.get("content-length"), "magic", data[:8])
    except Exception as e:
        print(path[:80], "ERR", e)

# favorite image via API?
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    r"""
curl -s -X POST http://127.0.0.1:8081/api/default \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"MYMPD_API_WEBRADIO_FAVORITE_SEARCH","params":{"offset":0,"limit":5,"expression":"(Name contains '"'Breakz'"')","sort":"Name","sortdesc":false}}' | head -c 800
echo
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace")[:1200])
c.close()
