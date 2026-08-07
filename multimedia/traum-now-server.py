#!/usr/bin/env python3
"""Serve /traum/* and allow clearing Spotify from the Pi screen."""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(
    os.environ.get(
        "TRAUM_NOW_ROOT",
        "/home/li/Traumuhr_Raspberry/multimedia/now",
    )
)
PORT = int(os.environ.get("TRAUM_NOW_PORT", "8099"))


def set_inactive() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "now.json").write_text(
        json.dumps({"active": False, "ts": time.time(), "cleared": True}),
        encoding="utf-8",
    )


def stop_mpd() -> None:
    """Radio / USB / Queue — alles aus."""
    try:
        subprocess.run(
            ["mpc", "--quiet", "stop"],
            timeout=3,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def disconnect_spotify() -> None:
    """Drop Spotify Connect session so the Pi screen can go back to MPD."""
    env = os.environ.copy()
    env.setdefault("XDG_RUNTIME_DIR", "/run/user/1000")
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    try:
        subprocess.run(
            ["systemctl", "--user", "restart", "raspotify.service"],
            env=env,
            timeout=20,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def stop_all_audio() -> None:
    """Zurück zum Menü: MPD stop + Spotify Connect trennen."""
    set_inactive()
    stop_mpd()
    disconnect_spotify()


def exit_to_hub_menu() -> dict:
    """Pi-Kiosk ← : same-origin Exit — Audio stop + Hub-Menü + Chromium/session beenden."""
    stop_all_audio()
    hub_ok = False
    try:
        import urllib.request

        req = urllib.request.Request(
            "http://127.0.0.1:8083/goto",
            data=b'{"app":"menu"}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2) as r:
            r.read()
            hub_ok = True
    except Exception:
        pass
    # Falls Hub schon gekillt hat oder nicht erreichbar: lokal aufräumen
    for pat in (
        "traum-chromium-mm",
        "chromium.*127.0.0.1:8081",
        "multimedia/session.py",
        "multimedia/launch_kiosk.sh",
    ):
        try:
            subprocess.run(
                ["pkill", "-f", pat],
                timeout=3,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
    return {"ok": True, "hub": hub_ok, "stopped": True}


def mpd_song() -> dict:
    """Current MPD track for the cover marquee."""
    out = {
        "playing": False,
        "title": "",
        "artist": "",
        "album": "",
        "file": "",
        "ts": time.time(),
    }
    try:
        cur = subprocess.run(
            ["mpc", "-f", "%artist%\t%title%\t%album%\t%file%", "current"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        line = (cur.stdout or "").strip()
        if line:
            parts = line.split("\t")
            while len(parts) < 4:
                parts.append("")
            out["artist"], out["title"], out["album"], out["file"] = parts[:4]
        st = subprocess.run(
            ["mpc", "status"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        out["playing"] = "[playing]" in (st.stdout or "")
    except Exception:
        pass
    return out


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        # /clear = nur Spotify Connect trennen (darf MPD/Radio/USB NICHT stoppen)
        if path in ("/clear", "/clear/", "/traum/clear"):
            set_inactive()
            disconnect_spotify()
            body = json.dumps({"ok": True, "active": False}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # /stop = nur Audio aus
        if path in ("/stop", "/stop/", "/traum/stop"):
            stop_all_audio()
            body = json.dumps({"ok": True, "active": False, "stopped": True}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # /exit = Pi ← Menü (same-origin aus myMPD :8081)
        if path in ("/exit", "/exit/", "/traum/exit"):
            result = exit_to_hub_menu()
            body = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/song.json", "/song", "/traum/song.json", "/traum/song"):
            body = json.dumps(mpd_song(), ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/now.json", "/traum/now.json"):
            self.path = "/now.json"
        elif path.startswith("/traum/"):
            self.path = path[len("/traum") :] or "/"
        return SimpleHTTPRequestHandler.do_GET(self)

    def do_POST(self) -> None:  # noqa: N802
        return self.do_GET()


def write_song_file() -> None:
    """nginx serves /traum/ as static files from ROOT — keep song.json fresh."""
    try:
        (ROOT / "song.json").write_text(
            json.dumps(mpd_song(), ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass


def song_writer_loop() -> None:
    while True:
        write_song_file()
        time.sleep(1.0)


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    cover_js = ROOT.parent / "traum-cover.js"
    link = ROOT / "traum-cover.js"
    if cover_js.is_file():
        try:
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to(cover_js)
        except OSError:
            import shutil

            shutil.copy2(cover_js, link)
    write_song_file()
    threading.Thread(target=song_writer_loop, daemon=True).start()
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
