#!/usr/bin/env python3
from __future__ import annotations
import os

import re
import urllib.request

HOST = ("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081")
html = urllib.request.urlopen(HOST + "/", timeout=30).read().decode("utf-8", "replace")
srcs = re.findall(r'src="([^"]+\.js[^"]*)"', html)
print("srcs", srcs)
for s in srcs:
    u = s if s.startswith("http") else HOST + "/" + s.lstrip("/")
    try:
        data = urllib.request.urlopen(u, timeout=60).read()
    except Exception as e:
        print("fail", u, e)
        continue
    t = data.decode("utf-8", "replace")
    hits = []
    for needle in (
        "WEBRADIO_FAVORITE_SEARCH",
        "appGoto",
        "sendAPI",
        "BrowseRadioFavorites",
        "expression",
    ):
        if needle in t:
            hits.append(f"{needle}:{t.count(needle)}")
    if hits:
        print("HIT", u, "len", len(t), "|", ", ".join(hits))
        # print nearby for SEARCH
        i = t.find("WEBRADIO_FAVORITE_SEARCH")
        if i >= 0:
            print("--- SEARCH ---")
            print(t[max(0, i - 200) : i + 500])
        i = t.find("function appGoto")
        if i < 0:
            i = t.find("appGoto=")
        if i < 0:
            i = t.find("appGoto(")
        if i >= 0:
            print("--- appGoto ---")
            print(t[i : i + 600])
