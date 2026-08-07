#!/usr/bin/env python3
"""Radio = Favoriten mit Filter-Buttons (Country/Genres) — einzelne Sender, keine Land-Playlist."""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.request

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

NAV = [
    {"ligature": "home", "title": "Home", "options": ["Home"]},
    {"ligature": "play_arrow", "title": "Playback", "options": ["Playback"]},
    {"ligature": "queue_music", "title": "Queue", "options": ["Queue"]},
    {"ligature": "library_music", "title": "Browse", "options": ["Browse"]},
    {
        "ligature": "radio",
        "title": "Radio",
        "options": ["Browse", "Radio", "Favorites"],
    },
    {"ligature": "search", "title": "Search", "options": ["Search"]},
]

# Schlankes Home
HOME = [
    {
        "type": "icon",
        "name": "USB Musik",
        "ligature": "folder",
        "bgcolor": "#2e7d32",
        "color": "#f8f9fa",
        "image": "",
        "cmd": "appGoto",
        "options": ["Browse", "Filesystem"],
    }
]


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


def main() -> int:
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

    nav_json = json.dumps(NAV, ensure_ascii=False, separators=(",", ":"))
    home_ndjson = "\n".join(json.dumps(x, ensure_ascii=False) for x in HOME) + "\n"

    sftp = c.open_sftp()
    with sftp.file("/tmp/navbar_radio_fav.json", "w") as f:
        f.write(nav_json + "\n")
    with sftp.file("/tmp/home_list_ok.ndjson", "w") as f:
        f.write(home_ndjson)
    # deploy latest sync_radios.py
    local_sync = os.path.join(
        os.path.dirname(__file__), "..", "multimedia", "sync_radios.py"
    )
    local_sync = os.path.normpath(local_sync)
    sftp.put(local_sync, "/home/li/Traumuhr_Raspberry/multimedia/sync_radios.py")
    sftp.close()

    script = rf"""
set -e
export MPD_HOST=127.0.0.1

systemctl stop mympd
sleep 1

# Favoriten neu aufbauen (mit Country + Genres in m3u)
mkdir -p /var/lib/mympd/webradios
rm -f /var/lib/mympd/webradios/*.m3u
MYMPD_WEBRADIOS=/var/lib/mympd/webradios \
MPD_PLAYLISTS=/home/li/Traumuhr_Raspberry/multimedia/playlists \
python3 /home/li/Traumuhr_Raspberry/multimedia/sync_radios.py
chown -R li:li /var/lib/mympd/webradios
echo "fav_files=$(ls /var/lib/mympd/webradios/*.m3u 2>/dev/null | wc -l)"
# Sample
head -12 "$(ls /var/lib/mympd/webradios/*.m3u | head -1)" || true

# Nav + schlankes Home
cp /tmp/navbar_radio_fav.json /var/lib/mympd/state/navbar_icons
cp /tmp/home_list_ok.ndjson /var/lib/mympd/state/home_list

# WebradioDB-Onlinesuche aus (Favoriten-Filter statt DB-Suche)
printf 'false' > /var/lib/mympd/config/webradiodb

# webui: Einzelklick = einen Sender abspielen (nicht ganze Liste)
python3 << 'PY'
import json
from pathlib import Path
p = Path('/var/lib/mympd/state/webui_settings')
try:
    data = json.loads(p.read_text(encoding='utf-8') or '{{}}')
except Exception:
    data = {{}}
if not isinstance(data, dict):
    data = {{}}
data['clickRadioFavorites'] = 'replacePlay'
data['bgCover'] = data.get('bgCover', True)
# keep color filter if set
if 'bgCssFilter' not in data:
    data['bgCssFilter'] = 'opacity(40%)'
p.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
print('webui clickRadioFavorites', data.get('clickRadioFavorites'))
PY

# view: Name/Genre/Country sichtbar
printf '%s' '{{"mode":"table","fields":["Name","Genre","Country"]}}' \
  > /var/lib/mympd/state/view_browse_radio_favorites

chown li:li /var/lib/mympd/state/navbar_icons /var/lib/mympd/state/home_list \
  /var/lib/mympd/state/webui_settings \
  /var/lib/mympd/state/view_browse_radio_favorites \
  /var/lib/mympd/config/webradiodb

systemctl start mympd
sleep 3
systemctl is-active mympd
"""
    # Fix the f-string doubling - use regular string with PASS
    script = script.replace("{PASS}", PASS)
    # The python heredoc used {{ }} for format - but we're not using .format
    # Actually I used rf""" and then {{ which becomes { in output - good for the remote python
    # Wait - rf""" with {{ becomes { - good
    # But I also had .replace PASS - the script uses no {PASS} currently with echo

    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=180,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()

    # verify search API
    try:
        r = api("MYMPD_API_SETTINGS_GET")["result"]
        print(
            "navbar Radio",
            [x for x in (r.get("navbarIcons") or []) if x.get("title") == "Radio"],
        )
        print("clickRadioFavorites", (r.get("webuiSettings") or {}).get("clickRadioFavorites"))
        print("featWebradioDB", (r.get("features") or {}).get("featWebradioDB"))
        # search all favorites
        s = api(
            "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
            {
                "offset": 0,
                "limit": 5,
                "expression": "",
                "sort": "Name",
                "sortdesc": False,
            },
        )
        res = s.get("result") or {}
        print("favorites total", res.get("totalEntities"), "sample", res.get("returnedEntities"))
        for row in (res.get("data") or [])[:3]:
            print(
                " ",
                row.get("Name"),
                "|",
                row.get("Country"),
                "|",
                row.get("Genre") or row.get("Genres"),
            )
        # filter Germany
        s2 = api(
            "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
            {
                "offset": 0,
                "limit": 5,
                "expression": "(Country contains 'Germany')",
                "sort": "Name",
                "sortdesc": False,
            },
        )
        r2 = s2.get("result") or {}
        print("filter Germany", r2.get("totalEntities"), s2.get("error"))
    except Exception as e:
        print("verify", e, flush=True)

    print(
        "DONE — Radio → Favoriten.\n"
        "Oben Tag wählen: Country / Genres → eingrenzen → einen Sender tippen.\n"
        "Hard-Reload / Multimedia neu öffnen.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
