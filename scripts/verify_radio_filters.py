#!/usr/bin/env python3
import os
import json
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
def api(m, p=None):
    b = json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p or {}}).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=b,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


r = api("MYMPD_API_SETTINGS_GET")["result"]
print("Radio nav", [x for x in r["navbarIcons"] if x.get("title") == "Radio"])
print("click", (r.get("webuiSettings") or {}).get("clickRadioFavorites"))
print("webradioDB", (r.get("features") or {}).get("featWebradioDB"))
for expr in (
    "(Country contains 'Germany')",
    "(Genres contains 'jazz')",
    "(Genres contains 'news')",
):
    s = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": 0,
            "limit": 2,
            "expression": expr,
            "sort": "Name",
            "sortdesc": False,
        },
    )
    res = s.get("result") or {}
    print(expr, "ret=", res.get("returnedEntities"), "total=", res.get("totalEntities"))
    for row in (res.get("data") or [])[:2]:
        print("  ", row.get("Name"), "|", row.get("Country"), "|", row.get("Genres"))
