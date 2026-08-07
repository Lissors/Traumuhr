#!/usr/bin/env python3
"""Pull myMPD CSS rules for navbar / background / mobile."""
from __future__ import annotations
import os

import gzip
import re
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
BASE = f"http://{HOST}:8081"


def get(path: str) -> str:
    raw = urllib.request.urlopen(BASE + path, timeout=30).read()
    if raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw).decode("utf-8", "replace")
    return raw.decode("utf-8", "replace")


def main() -> None:
    css = get("/css/combined.css")
    print("css_len", len(css))
    for needle in (
        "navbar",
        "albumartbg",
        "background-size",
        "not-mobile",
        "mobile",
        "#navbar",
        ".navbar",
        "sidebar",
        "@media",
    ):
        print(needle, css.lower().count(needle.lower()))

    # extract relevant chunks
    for pat in [
        r"[^{}]*navbar[^{]*\{[^}]*\}",
        r"[^{}]*albumartbg[^{]*\{[^}]*\}",
        r"@media[^{]+\{(?:[^{}]|\{[^}]*\})*\}",
    ]:
        ms = list(re.finditer(pat, css, re.I))
        print("\nPAT", pat[:40], "count", len(ms))
        for m in ms[:8]:
            s = re.sub(r"\s+", " ", m.group(0))[:240]
            print(" ", s)

    custom = get("/custom.css")
    print("\nCUSTOM", repr(custom[:500]), "len", len(custom))


if __name__ == "__main__":
    main()
