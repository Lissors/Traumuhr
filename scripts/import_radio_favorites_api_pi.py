#!/usr/bin/env python3
"""Import webradio favorites into myMPD via API (m3u alone is ignored by v25 index)."""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REMOTE_WEBRADIOS = "/var/lib/mympd/webradios"


def api(method: str, params: dict | None = None) -> dict:
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def parse_m3u(text: str) -> dict | None:
    name = ""
    genres: list[str] = []
    country = ""
    homepage = ""
    codec = "MP3"
    bitrate = 0
    uri = ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line == "#EXTM3U":
            continue
        if line.startswith("#EXTINF:"):
            # #EXTINF:-1,Name
            if "," in line:
                name = line.split(",", 1)[1].strip()
        elif line.startswith("#PLAYLIST:"):
            name = line.split(":", 1)[1].strip() or name
        elif line.startswith("#EXTGENRE:"):
            genres = [g.strip() for g in line.split(":", 1)[1].split(",") if g.strip()]
        elif line.startswith("#COUNTRY:"):
            country = line.split(":", 1)[1].strip()
        elif line.startswith("#HOMEPAGE:"):
            homepage = line.split(":", 1)[1].strip()
        elif line.startswith("#CODEC:"):
            codec = line.split(":", 1)[1].strip() or "MP3"
        elif line.startswith("#BITRATE:"):
            try:
                bitrate = int(line.split(":", 1)[1].strip())
            except ValueError:
                bitrate = 0
        elif not line.startswith("#"):
            uri = line
    if not uri.startswith("http"):
        return None
    if not name:
        name = uri
    return {
        "name": name[:200],
        "streamUri": uri,
        "oldName": "",
        "genres": genres[:12] or ["Various"],
        "image": "",
        "homepage": homepage,
        "country": country or "Unknown",
        "languages": [],
        "region": "",
        "description": "",
        "codec": codec.split(",")[0].strip()[:32] or "MP3",
        "bitrate": bitrate,
    }


def main() -> int:
    # pull m3u list via sftp
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()
    names = sftp.listdir(REMOTE_WEBRADIOS)
    stations = []
    for fn in names:
        if not fn.endswith(".m3u"):
            continue
        with sftp.file(f"{REMOTE_WEBRADIOS}/{fn}", "r") as f:
            raw = f.read().decode("utf-8", "replace")
        st = parse_m3u(raw)
        if st:
            stations.append(st)
    sftp.close()

    # clear index + wipe so only API-imported remain
    script = r"""
systemctl stop mympd
rm -f /var/lib/mympd/tags/webradio_favorites.mpack
rm -f /var/lib/mympd/webradios/*.m3u
systemctl start mympd
sleep 2
systemctl is-active mympd
"""
    import base64

    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()

    print(f"importing {len(stations)} favorites via API…", flush=True)
    ok = 0
    err = 0
    # dedupe by stream uri
    seen = set()
    for st in stations:
        uri = st["streamUri"]
        if uri in seen:
            continue
        seen.add(uri)
        try:
            r = api("MYMPD_API_WEBRADIO_FAVORITE_SAVE", st)
            if r.get("error"):
                err += 1
                if err <= 5:
                    print("ERR", st["name"], r["error"], flush=True)
            else:
                ok += 1
        except Exception as e:
            err += 1
            if err <= 5:
                print("EXC", st["name"], e, flush=True)
        if ok and ok % 50 == 0:
            print(f"  …{ok}", flush=True)

    r = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": 0,
            "limit": 5,
            "expression": "",
            "sort": "Name",
            "sortdesc": False,
        },
    )
    total = (r.get("result") or {}).get("totalEntities")
    print(f"done ok={ok} err={err} indexed={total}", flush=True)
    r2 = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": 0,
            "limit": 3,
            "expression": "(Country contains 'Germany')",
            "sort": "Name",
            "sortdesc": False,
        },
    )
    print("Germany filter", (r2.get("result") or {}).get("totalEntities"), flush=True)
    r3 = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": 0,
            "limit": 3,
            "expression": "(Genres contains 'jazz')",
            "sort": "Name",
            "sortdesc": False,
        },
    )
    print("Genres jazz filter", (r3.get("result") or {}).get("totalEntities"), flush=True)
    for row in ((r2.get("result") or {}).get("data") or [])[:3]:
        print(" ", row.get("Name"), row.get("Country"), row.get("Genres"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
