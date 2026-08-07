#!/usr/bin/env python3
"""Collect distinct Country / Genres from myMPD favorites."""
from __future__ import annotations
import os

import json
import urllib.request
from collections import Counter

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
def api(m, p=None):
    b = json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p or {}}).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=b,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


countries: Counter[str] = Counter()
genres: Counter[str] = Counter()
offset = 0
total = None
while total is None or offset < total:
    s = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": offset,
            "limit": 200,
            "expression": "",
            "sort": "Name",
            "sortdesc": False,
        },
    )
    res = s.get("result") or {}
    total = int(res.get("totalEntities") or 0)
    data = res.get("data") or []
    if not data:
        break
    for row in data:
        c = (row.get("Country") or "").strip()
        if c:
            countries[c] += 1
        g = row.get("Genres")
        if isinstance(g, list):
            for x in g:
                x = str(x).strip()
                if x:
                    genres[x] += 1
        elif isinstance(g, str) and g.strip():
            for x in g.split(","):
                x = x.strip()
                if x:
                    genres[x] += 1
    offset += len(data)

print("total", total)
print("countries", len(countries))
for k, v in countries.most_common(30):
    print(f"  {k}: {v}")
print("genres", len(genres))
for k, v in genres.most_common(40):
    print(f"  {k}: {v}")
