#!/usr/bin/env python3
"""Try saving one favorite via API and re-search."""
from __future__ import annotations
import os

import json
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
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


def main() -> None:
    s = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SAVE",
        {
            "name": "Traumuhr Test Radio",
            "streamUri": "https://wdr-wdr2-rheinland.icecastssl.wdr.de/wdr/wdr2/rheinland/mp3/128/stream.mp3",
            "oldName": "",
            "genres": ["pop", "news"],
            "image": "",
            "homepage": "",
            "country": "Germany",
            "languages": ["German"],
            "region": "",
            "description": "test",
            "codec": "MP3",
            "bitrate": 128,
        },
    )
    print("SAVE", s)
    r = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": 0,
            "limit": 10,
            "expression": "",
            "sort": "Name",
            "sortdesc": False,
        },
    )
    print("SEARCH", r)
    r2 = api(
        "MYMPD_API_WEBRADIO_FAVORITE_GET_BY_NAME",
        {"name": "Traumuhr Test Radio"},
    )
    print("GET", r2)


if __name__ == "__main__":
    main()
