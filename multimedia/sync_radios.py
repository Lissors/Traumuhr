#!/usr/bin/env python3
"""Sync Webradio: myMPD-Favoriten + MPD-Playlists nach Land und Genre."""
from __future__ import annotations

import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

API_HOSTS = [
    "https://de1.api.radio-browser.info",
    "https://nl1.api.radio-browser.info",
    "https://at1.api.radio-browser.info",
]

COUNTRIES = [
    "Germany",
    "Austria",
    "Switzerland",
    "Spain",
    "France",
    "United Kingdom",
    "United States of America",
    "Italy",
    "Netherlands",
]

# Radio-Browser language=… (exakte Codes; kein "eu" — zu viel Müll)
LANGUAGES = [
    "basque",
    "euskera",
    "catalan",
    "galician",
    "occitan",
]

# Zusätzliche Tag-/Regions-Suchen (Baskenland etc.)
EXTRA_QUERIES = [
    {"tag": "basque"},
    {"tag": "basque music"},
    {"state": "Basque Country"},
    {"name": "euskadi"},
    {"name": "eitb"},
]

GENRES = [
    "jazz",
    "classical",
    "news",
    "pop",
    "rock",
    "electronic",
    "folk",
    "oldies",
    "chillout",
    "hiphop",
    "basque",
]

PER_COUNTRY = int(os.environ.get("RADIO_PER_COUNTRY", "30"))
PER_GENRE = int(os.environ.get("RADIO_PER_GENRE", "25"))
PER_LANGUAGE = int(os.environ.get("RADIO_PER_LANGUAGE", "40"))
PER_EXTRA = int(os.environ.get("RADIO_PER_EXTRA", "40"))
FAV_DIR = Path(os.environ.get("MYMPD_WEBRADIOS", "/var/lib/mympd/webradios"))
PL_DIR = Path(
    os.environ.get(
        "MPD_PLAYLISTS",
        "/home/li/Traumuhr_Raspberry/multimedia/playlists",
    )
)

CTX = ssl.create_default_context()

EXTRAS = [
    (
        "WDR 2 Rheinland",
        "https://wdr-wdr2-rheinland.icecastssl.wdr.de/wdr/wdr2/rheinland/mp3/128/stream.mp3",
        "Germany",
        ["pop", "news"],
    ),
    (
        "SWR3",
        "https://liveradio.swr.de/sw282p3/swr3/play.mp3",
        "Germany",
        ["pop"],
    ),
    (
        "BAYERN 1 Franken",
        "https://dispatcher.rndfnk.com/br/br1/franken/mp3/mid",
        "Germany",
        ["pop", "news"],
    ),
    (
        "Radio Paradise",
        "http://stream.radioparadise.com/aac-128",
        "United States of America",
        ["pop", "eclectic"],
    ),
]


def _get(path: str):
    headers = {
        "User-Agent": "TraumuhrRadioSync/1.0",
        "Accept": "application/json",
    }
    for host in API_HOSTS:
        url = host.rstrip("/") + path
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30, context=CTX) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except Exception as e:
            print(f"warn {host}: {e}", file=sys.stderr)
    return None


def _safe_file(url: str) -> str:
    s = re.sub(r"^https?://", "https___", url.strip())
    s = re.sub(r"[^\w.\-]+", "_", s)
    return s[:180]


def _slug(s: str) -> str:
    s = s.strip().replace(" ", "_")
    s = re.sub(r"[^\w\-]+", "", s)
    return s[:60] or "x"


def _ok(st: dict) -> bool:
    url = (st.get("url_resolved") or st.get("url") or "").strip()
    if not url.startswith("http") or url.endswith(".html"):
        return False
    if st.get("lastcheckok") == 0:
        return False
    return True


def _write_fav(
    out: Path,
    name: str,
    stream: str,
    country: str,
    genres: list[str],
    homepage: str = "",
    bitrate: int = 0,
    codec: str = "MP3",
) -> None:
    path = out / (_safe_file(stream) + ".m3u")
    genre = ",".join(genres[:8]) if genres else "Various"
    safe_name = name.replace(",", " ").strip() or "Radio"
    lines = [
        "#EXTM3U",
        f"#EXTINF:-1,{safe_name}",
        f"#PLAYLIST:{safe_name}",
        f"#EXTGENRE:{genre}",
        f"#COUNTRY:{country or 'Unknown'}",
        f"#CODEC:{(codec or 'MP3').split(',')[0].strip()}",
    ]
    if bitrate:
        lines.append(f"#BITRATE:{bitrate}")
    if homepage:
        lines.append(f"#HOMEPAGE:{homepage}")
    lines.append(stream)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _merge_station(found: dict[str, dict], st: dict, *extra_tags: str) -> None:
    if not _ok(st):
        return
    url = (st.get("url_resolved") or st.get("url") or "").strip()
    if not url:
        return
    prev = found.get(url)
    tags: set[str] = set()
    if prev:
        tags.update(
            t.strip() for t in (prev.get("tags") or "").split(",") if t.strip()
        )
    tags.update(t.strip() for t in (st.get("tags") or "").split(",") if t.strip())
    for t in extra_tags:
        if t:
            tags.add(t)
    base = prev or dict(st)
    base["tags"] = ",".join(sorted(tags))
    # Sprache mitführen, falls API sie setzt
    if not (base.get("country") or "").strip() and (st.get("country") or "").strip():
        base["country"] = st["country"]
    found[url] = base


def collect() -> dict[str, dict]:
    found: dict[str, dict] = {}

    for country in COUNTRIES:
        q = urllib.parse.urlencode(
            {
                "country": country,
                "hidebroken": "true",
                "order": "votes",
                "reverse": "true",
                "limit": str(PER_COUNTRY),
            }
        )
        for st in _get(f"/json/stations/search?{q}") or []:
            _merge_station(found, st)

    for tag in GENRES:
        if tag == "basque":
            continue  # kommt über LANGUAGES / EXTRA_QUERIES
        q = urllib.parse.urlencode(
            {
                "tag": tag,
                "hidebroken": "true",
                "order": "votes",
                "reverse": "true",
                "limit": str(PER_GENRE),
            }
        )
        for st in _get(f"/json/stations/search?{q}") or []:
            _merge_station(found, st, tag)

    for lang in LANGUAGES:
        q = urllib.parse.urlencode(
            {
                "language": lang,
                "hidebroken": "true",
                "order": "votes",
                "reverse": "true",
                "limit": str(PER_LANGUAGE),
            }
        )
        for st in _get(f"/json/stations/search?{q}") or []:
            # Baskisch einheitlich als Genre-Tag für den UI-Filter
            extra = "basque" if lang in ("basque", "euskera") else lang
            _merge_station(found, st, extra)

    for params in EXTRA_QUERIES:
        q = urllib.parse.urlencode(
            {
                **params,
                "hidebroken": "true",
                "order": "votes",
                "reverse": "true",
                "limit": str(PER_EXTRA),
            }
        )
        for st in _get(f"/json/stations/search?{q}") or []:
            _merge_station(found, st, "basque")

    for name, url, country, tags in EXTRAS:
        found[url] = {
            "name": name,
            "url_resolved": url,
            "country": country,
            "tags": ",".join(tags),
            "bitrate": 128,
            "codec": "MP3",
            "homepage": "",
        }
    return found


def write_playlists(stations: dict[str, dict], pl_dir: Path) -> None:
    pl_dir.mkdir(parents=True, exist_ok=True)
    # remove old generated radio playlists
    for p in pl_dir.glob("Land_*.m3u"):
        p.unlink(missing_ok=True)
    for p in pl_dir.glob("Genre_*.m3u"):
        p.unlink(missing_ok=True)

    by_country: dict[str, list[tuple[str, str]]] = defaultdict(list)
    by_genre: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for url, st in stations.items():
        name = (st.get("name") or "Radio").strip()
        country = (st.get("country") or "Unknown").strip()
        by_country[country].append((name, url))
        for tag in (st.get("tags") or "").split(","):
            t = tag.strip().lower()
            if t in GENRES:
                by_genre[t].append((name, url))

    def dump(path: Path, items: list[tuple[str, str]]) -> None:
        # dedupe urls keep order
        seen = set()
        lines = ["#EXTM3U"]
        for name, url in items:
            if url in seen:
                continue
            seen.add(url)
            lines.append(f"#EXTINF:-1,{name.replace(',', ' ')}")
            lines.append(url)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    for country, items in sorted(by_country.items()):
        dump(pl_dir / f"Land_{_slug(country)}.m3u", items)
    for genre, items in sorted(by_genre.items()):
        dump(pl_dir / f"Genre_{_slug(genre)}.m3u", items)

    # Übersicht
    overview = ["#EXTM3U"]
    for country in sorted(by_country):
        overview.append(f"#EXTINF:-1,→ Land {country}")
        # playlist refs not supported as http — skip, just list top 1 as marker
    (pl_dir / "Radio_README.txt").write_text(
        "Land_*.m3u = Sender nach Land\n"
        "Genre_*.m3u = Sender nach Genre\n"
        "In myMPD: Browse → Playlists → Land_… / Genre_…\n"
        "Oder: Browse → Radio → Favoriten (Filter Land/Genre).\n",
        encoding="utf-8",
    )
    print(
        f"playlists: {len(by_country)} countries, {len(by_genre)} genres → {pl_dir}"
    )


def _api_save_favorite(
    name: str,
    stream: str,
    country: str,
    genres: list[str],
    homepage: str = "",
    bitrate: int = 0,
    codec: str = "MP3",
) -> bool:
    """Register favorite in running myMPD (m3u files alone are not enough)."""
    api = os.environ.get("MYMPD_API", "http://127.0.0.1:8082/api/default")
    gs = [g for g in genres if g][:12]
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "MYMPD_API_WEBRADIO_FAVORITE_SAVE",
        "params": {
            "name": (name or "Radio")[:200],
            "oldName": "",
            "streamUri": stream,
            "genre": ",".join(gs),
            "genres": gs,
            "country": country or "Unknown",
            "region": "",
            "language": "",
            "languages": [],
            "codec": (codec or "MP3").split(",")[0].strip() or "MP3",
            "bitrate": int(bitrate or 0),
            "homepage": homepage or "",
            "description": "",
            "image": "",
        },
    }
    try:
        req = urllib.request.Request(
            api,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "TraumuhrRadioSync/1.0"},
        )
        with urllib.request.urlopen(req, timeout=20, context=CTX) as resp:
            obj = json.loads(resp.read().decode("utf-8", "replace"))
        return "error" not in obj
    except Exception as e:
        print(f"warn api save {name}: {e}", file=sys.stderr)
        return False


def main() -> int:
    fav = FAV_DIR
    fav.mkdir(parents=True, exist_ok=True)
    for old in fav.glob("*.m3u"):
        old.unlink(missing_ok=True)

    stations = collect()
    n = 0
    n_api = 0
    for url, st in stations.items():
        name = (st.get("name") or "Radio").strip() or "Radio"
        country = (st.get("country") or "Unknown").strip()
        tags = [
            t.strip()
            for t in (st.get("tags") or "").split(",")
            if t.strip()
        ]
        try:
            br = int(st.get("bitrate") or 0)
        except (TypeError, ValueError):
            br = 0
        codec = (st.get("codec") or "MP3")
        homepage = st.get("homepage") or ""
        _write_fav(
            fav,
            name,
            url,
            country,
            tags,
            homepage=homepage,
            bitrate=br,
            codec=codec,
        )
        n += 1
        if _api_save_favorite(
            name, url, country, tags, homepage=homepage, bitrate=br, codec=codec
        ):
            n_api += 1

    write_playlists(stations, PL_DIR)
    print(f"favorites: {n} → {fav}")
    print(f"mympd_api_saved: {n_api}")
    return 0 if n else 1


if __name__ == "__main__":
    raise SystemExit(main())
