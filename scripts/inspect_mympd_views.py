#!/usr/bin/env python3
"""Locate 'views' usage in myMPD combined.js and probe settings API."""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
BASE = f"http://{HOST}:8081"


def api(method: str, params: dict | None = None) -> dict:
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(
        f"{BASE}/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    js = urllib.request.urlopen(f"{BASE}/js/combined.js", timeout=60).read().decode(
        "utf-8", "replace"
    )
    print("js_len", len(js))
    # error was at 13:444049 — try offset near 444049 if single-line-ish
    for needle in ("views", "viewBrowse", "webuiSettings", "featLibrary"):
        n = js.count(needle)
        print(f"count({needle})={n}")
    # show contexts for views
    for m in re.finditer(r"views", js):
        i = m.start()
        ctx = js[max(0, i - 60) : i + 80].replace("\n", " ")
        print("CTX", ctx)
        if m.start() > 5:  # only first few
            break
    # more contexts
    shown = 0
    for m in re.finditer(r"views", js):
        i = m.start()
        print(f"@{i}:", js[max(0, i - 40) : i + 60].replace("\n", " "))
        shown += 1
        if shown >= 15:
            break

    # If error column 444049 on line 13 — find line 13
    lines = js.splitlines()
    print("num_lines", len(lines))
    if len(lines) >= 13:
        line = lines[12]
        print("line13_len", len(line))
        col = 444049
        if col < len(line):
            print("AROUND_ERR:", line[max(0, col - 80) : col + 80])
        else:
            print("col beyond line13; maybe 0-index offset in file")
            # try absolute offset
            if col < len(js):
                print("ABS:", js[max(0, col - 80) : col + 80].replace("\n", "\\n"))

    r = api("MYMPD_API_SETTINGS_GET")
    result = r.get("result") or {}
    print("top_keys_sample", sorted(result.keys())[:40])
    # any key containing view
    view_keys = [k for k in result if "view" in k.lower() or "View" in k]
    print("view_keys", view_keys)
    for k in view_keys[:20]:
        v = result[k]
        print(k, type(v).__name__, str(v)[:120])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
