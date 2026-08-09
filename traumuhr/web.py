"""ESP-analogue Traumuhr web UI (menu, WLAN/Zeit, Video, Dateien, AP)."""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import brightness
from . import config
from . import fileserver
from . import i18n
from . import netctl
from . import ntfy
from . import alarm_cfg
from . import audio
from . import perf
from . import preview
from . import state
from . import themes
from . import thumbs

HOST = "0.0.0.0"
PAGES = Path(__file__).resolve().parent / "webpages"


def _web_port() -> int:
    """Backend listen port (often 8080). Public URLs use netctl.PUBLIC_WEB_PORT."""
    return int(os.environ.get("TRAUMUHR_WEB_PORT", str(netctl.BACKEND_WEB_PORT)))


def _public_portal() -> str:
    return netctl.portal_url()


def _page(name: str) -> bytes:
    return (PAGES / name).read_bytes()


def _parse_multipart(content_type: str, body: bytes) -> tuple[str, bytes]:
    """Return (filename, file_bytes) from multipart/form-data body."""
    if "boundary=" not in content_type:
        raise ValueError("no boundary")
    boundary = content_type.split("boundary=", 1)[1].strip().strip('"')
    delim = b"--" + boundary.encode("ascii", "ignore")
    for part in body.split(delim):
        if not part or part in (b"--", b"--\r\n", b"\r\n"):
            continue
        if part.startswith(b"--"):
            continue
        if part.startswith(b"\r\n"):
            part = part[2:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        header_blob, sep, data = part.partition(b"\r\n\r\n")
        if not sep:
            continue
        headers = header_blob.decode("utf-8", "replace")
        if "filename=" not in headers:
            continue
        # filename="..."
        fname = ""
        for line in headers.split("\r\n"):
            if "filename=" in line:
                frag = line.split("filename=", 1)[1].strip()
                if frag.startswith('"'):
                    fname = frag.split('"', 2)[1]
                else:
                    fname = frag.split(";", 1)[0].strip()
        if data.endswith(b"\r\n"):
            data = data[:-2]
        return fname, data
    raise ValueError("no file part")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        pass

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file_bytes(
        self,
        fpath: Path,
        content_type: str,
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        """Stream a file with optional HTTP Range (mobile/VPN friendly)."""
        try:
            size = fpath.stat().st_size
        except OSError:
            self._text(404, "not found")
            return
        range_h = self.headers.get("Range") or ""
        start, end = 0, size - 1
        code = 200
        if range_h.startswith("bytes=") and size > 0:
            spec = range_h.split("=", 1)[1].strip()
            left, _, right = spec.partition("-")
            try:
                if left == "":
                    # suffix: bytes=-N
                    suffix = int(right) if right else size
                    start = max(0, size - suffix)
                else:
                    start = int(left)
                    end = int(right) if right else size - 1
                end = min(end, size - 1)
                if start > end or start < 0:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                code = 206
            except ValueError:
                start, end = 0, size - 1
                code = 200
        length = end - start + 1
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        try:
            with fpath.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _json(self, code: int, obj: object) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, raw, "application/json; charset=utf-8")

    def _text(self, code: int, text: str) -> None:
        self._send(code, text.encode("utf-8"), "text/plain; charset=utf-8")

    def _redirect(self, loc: str) -> None:
        self.send_response(302)
        self.send_header("Location", loc)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _qs(self) -> dict[str, list[str]]:
        return parse_qs(urlparse(self.path).query)

    def _alarm_action(self, qs: dict[str, list[str]]) -> None:
        """Ntfy http-actions default to POST — must work for GET and POST.

        Display-App spielt den Wecker; traum-web nur Datei-IPC (wie /api/alarmCmd).
        """
        cmd = (qs.get("cmd") or [""])[0]
        if cmd == "snooze":
            alarm_cfg.request_cmd("alarmSnooze")
            self._text(200, "OK")
            return
        if cmd == "stop":
            alarm_cfg.request_cmd("alarmStop")
            self._text(200, "OK")
            return
        self._text(400, "unknown cmd")

    def _stream_mjpeg(self) -> None:
        """multipart/x-mixed-replace JPEG stream (~15 fps while client connected)."""
        import time

        boundary = b"frame"
        frame_s = 1.0 / 15.0
        self.send_response(200)
        self.send_header(
            "Content-Type", f"multipart/x-mixed-replace; boundary={boundary.decode()}"
        )
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.end_headers()
        preview.mark_view()
        last_seq = -1
        idle = 0
        try:
            while True:
                t0 = time.monotonic()
                preview.mark_view()
                data = preview.jpeg_bytes()
                cur = preview.seq()
                if data and cur != last_seq:
                    last_seq = cur
                    idle = 0
                    part = (
                        b"--"
                        + boundary
                        + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(data)).encode("ascii")
                        + b"\r\n\r\n"
                        + data
                        + b"\r\n"
                    )
                    self.wfile.write(part)
                    self.wfile.flush()
                else:
                    idle += 1
                    if idle > 50 and not data:
                        time.sleep(frame_s)
                        continue
                dt = time.monotonic() - t0
                if dt < frame_s:
                    time.sleep(frame_s - dt)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def do_GET(self) -> None:
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query)

        # phone captive-portal probes → Hub-WLAN (AP only)
        if netctl.ap_active() and netctl.is_captive_probe(path):
            self._redirect(_public_portal().rstrip("/") + "/wlan")
            return

        if path in ("/", "/index.html"):
            self._send(200, _page("index.html"), "text/html; charset=utf-8")
            return
        if path in ("/uhr", "/uhr.html"):
            self._send(200, _page("uhr.html"), "text/html; charset=utf-8")
            return
        # WLAN liegt im Hub (:8085 / nginx /wlan). Hier nur Zeit/Ntfy.
        if path in ("/zeit", "/zeit.html"):
            self._send(200, _page("zeit.html"), "text/html; charset=utf-8")
            return
        if path == "/wlan":
            # Direkt :8080 (ohne nginx) → Hub-wifi_web
            self._redirect("http://127.0.0.1:8085/wlan")
            return
        if path == "/video":
            self._send(200, _page("video.html"), "text/html; charset=utf-8")
            return
        if path == "/sd":
            self._send(200, _page("sd.html"), "text/html; charset=utf-8")
            return
        if path == "/sounds":
            self._send(200, _page("sounds.html"), "text/html; charset=utf-8")
            return
        if path == "/live":
            self._send(200, _page("live.html"), "text/html; charset=utf-8")
            return
        if path == "/i18n.js":
            self._send(200, _page("i18n.js"), "application/javascript; charset=utf-8")
            return
        if path == "/api/i18n":
            self._json(200, i18n.api_payload())
            return
        if path == "/api/lang":
            self._json(200, {"lang": i18n.get_lang(), "langs": list(i18n.LANGS)})
            return

        if path == "/api/preview.jpg":
            data = preview.jpeg_bytes()
            if not data:
                self._text(503, "no frame yet — open Live and wait a moment")
                return
            self._send(200, data, "image/jpeg")
            return
        if path == "/api/preview.mjpeg":
            self._stream_mjpeg()
            return

        if path == "/api/displayFps":
            st = perf.status()
            st["preview_viewers"] = preview.viewers_active()
            self._json(200, st)
            return

        if path == "/api/soundEvents":
            from . import sound_events

            try:
                since = int((qs.get("since") or ["0"])[0])
            except ValueError:
                since = 0
            self._json(200, sound_events.read_since(since))
            return

        if path == "/api/testAudioMeta":
            from . import chime as chime_mod

            kind = (qs.get("kind") or ["alarm"])[0]
            cfg = alarm_cfg.load()
            if kind == "chime":
                # Live mirror may pass h/m/cmm/sv from sound event
                try:
                    h = int((qs.get("h") or [""])[0])
                    m = int((qs.get("m") or [""])[0])
                    use_hm = True
                except ValueError:
                    use_hm = False
                if use_hm:
                    try:
                        cmm = int((qs.get("cmm") or [str(cfg.get("cmm", 0))])[0])
                    except ValueError:
                        cmm = int(cfg.get("cmm", 0))
                    try:
                        sv = int((qs.get("sv") or [str(cfg.get("sv", 0))])[0])
                    except ValueError:
                        sv = int(cfg.get("sv", 0))
                    paths = chime_mod.build_chime_paths(h, m, cmm, sv)
                    vol = alarm_cfg.pct_to_gain(cfg.get("cv", 10))
                    try:
                        if qs.get("vol"):
                            vol = float(qs.get("vol")[0])
                    except (TypeError, ValueError, IndexError):
                        pass
                else:
                    paths = chime_mod.test_chime_paths(cfg=cfg)
                    vol = alarm_cfg.pct_to_gain(cfg.get("cv", 10))
                self._json(
                    200,
                    {
                        "kind": "chime",
                        "count": len(paths),
                        "volume": vol,
                        "loop": False,
                    },
                )
                return
            if kind == "tick":
                from . import tick as tick_mod

                t0, t1 = tick_mod.paths()
                n = (1 if t0.is_file() else 0) + (1 if t1.is_file() else 0)
                vol = alarm_cfg.pct_to_gain(cfg.get("tv", 5))
                self._json(
                    200,
                    {
                        "kind": "tick",
                        "count": n,
                        "volume": vol,
                        "loop": True,
                    },
                )
                return
            p = chime_mod.test_alarm_path(cfg=cfg)
            vol = alarm_cfg.pct_to_gain(cfg.get("av", 10))
            self._json(
                200,
                {
                    "kind": "alarm",
                    "count": 1 if p else 0,
                    "volume": vol,
                    "loop": False,
                },
            )
            return

        if path == "/api/testAudioFile":
            from . import browser_audio
            from . import chime as chime_mod

            kind = (qs.get("kind") or ["alarm"])[0]
            try:
                idx = int((qs.get("i") or ["0"])[0])
            except ValueError:
                idx = 0
            cfg = alarm_cfg.load()
            if kind == "chime":
                try:
                    h = int((qs.get("h") or [""])[0])
                    m = int((qs.get("m") or [""])[0])
                    use_hm = True
                except ValueError:
                    use_hm = False
                if use_hm:
                    try:
                        cmm = int((qs.get("cmm") or [str(cfg.get("cmm", 0))])[0])
                    except ValueError:
                        cmm = int(cfg.get("cmm", 0))
                    try:
                        sv = int((qs.get("sv") or [str(cfg.get("sv", 0))])[0])
                    except ValueError:
                        sv = int(cfg.get("sv", 0))
                    paths = chime_mod.build_chime_paths(h, m, cmm, sv)
                else:
                    paths = chime_mod.test_chime_paths(cfg=cfg)
                if idx < 0 or idx >= len(paths):
                    self._text(404, "not found")
                    return
                fpath = paths[idx]
            elif kind == "tick":
                from . import tick as tick_mod

                t0, t1 = tick_mod.paths()
                seq = [p for p in (t0, t1) if p.is_file()]
                if not seq:
                    self._text(404, "not found")
                    return
                fpath = seq[idx % len(seq)]
            else:
                # Optional ak= from live alarm event
                try:
                    ak = int((qs.get("ak") or [""])[0])
                    fpath = alarm_cfg.resolve_alarm_path(ak)
                except ValueError:
                    fpath = chime_mod.test_alarm_path(cfg=cfg)
                if not fpath:
                    self._text(404, "not found")
                    return
            # Compact MP3 for phone/VPN — Pi keeps playing the original
            serve = browser_audio.materialize_browser_mp3(fpath)
            suf = serve.suffix.lower()
            ctype = (
                "audio/mpeg"
                if suf == ".mp3"
                else "audio/wav"
                if suf == ".wav"
                else "application/octet-stream"
            )
            self._send_file_bytes(serve, ctype)
            return

        if path == "/api/getStatus":
            self._json(200, netctl.get_status())
            return
        if path == "/api/getConfig":
            self._json(200, {"li": 0})
            return
        if path == "/api/getTz":
            tz = state.load().get("tz") or "CET-1CEST,M3.5.0,M10.5.0"
            self._json(200, {"tz": tz})
            return
        if path == "/api/getNtfy":
            self._json(200, ntfy.load())
            return
        if path == "/api/getAlarm":
            self._json(200, alarm_cfg.load())
            return
        if path == "/api/getPlaylist":
            self._json(200, {"tracks": alarm_cfg.list_alarm_tracks()})
            return
        if path == "/api/audioStatus":
            # Playback läuft in der Display-App — Busy aus Status-Datei
            tst = alarm_cfg.read_test_status()
            busy = bool(tst.get("busy"))
            st = audio.player.status()
            st["busy"] = busy
            st["test_mode"] = tst.get("mode")
            accept = (self.headers.get("Accept") or "").lower()
            if "application/json" in accept:
                self._json(200, st)
                return
            self._text(200, "true" if busy else "false")
            return
        if path == "/api/audioInfo":
            self._json(200, audio.player.status())
            return
        if path == "/api/alarmCmd":
            cmd = (qs.get("cmd") or [""])[0]
            if cmd in (
                "testChimeStart",
                "testChimeStop",
                "testAlarmStart",
                "testAlarmStop",
                "testTickStart",
                "testTickStop",
                "testStopAll",
            ):
                # Datei-IPC → Display-App spielt am Pi (nicht Browser/PC)
                alarm_cfg.request_cmd(cmd)
                self._text(200, "OK")
                return
            self._text(400, "unknown cmd")
            return
        if path == "/api/alarmAction":
            self._alarm_action(qs)
            return
        if path == "/api/brightness":
            self._json(200, brightness.status())
            return
        if path == "/api/status":
            vids = themes.list_video_meta()
            st = state.load()
            active, mode = state.resolve_active()
            theme = themes.get_theme(active)
            self._json(
                200,
                {
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "video": active,
                    "video_stored": st.get("video"),
                    "video_mode": mode,
                    "auto_interval_min": st.get("auto_interval_min", 60),
                    "auto_interval_choices": state.auto_interval_choices(),
                    "lang": i18n.get_lang(),
                    "theme": theme,
                    "videos": vids,
                    "screen": [config.SCREEN_W, config.SCREEN_H],
                },
            )
            return
        if path == "/api/themes":
            self._json(200, {"videos": themes.list_video_meta()})
            return
        if path == "/api/thumb":
            name = (qs.get("video") or qs.get("file") or [""])[0]
            name = Path(name).name
            tp = thumbs.ensure_thumb(name)
            if tp is None or not tp.is_file():
                self._text(404, "no thumb")
                return
            data = tp.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/sd/list":
            d = (qs.get("dir") or ["/"])[0]
            self._json(200, fileserver.list_dir(d))
            return
        if path == "/api/sd/download":
            p = (qs.get("path") or [""])[0]
            try:
                fp = fileserver.resolve_file(p)
                size = fp.stat().st_size
            except Exception:
                self._text(404, "not found")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header(
                "Content-Disposition", f'attachment; filename="{fp.name}"'
            )
            self.send_header("Content-Length", str(size))
            self.end_headers()
            # Stream (USB-Songs können groß sein)
            with fp.open("rb") as src:
                while True:
                    chunk = src.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            return

        # captive-portal style redirect in AP mode → Hub-WLAN
        if netctl.ap_active():
            self._redirect(_public_portal().rstrip("/") + "/wlan")
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query)
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b""

        # Ntfy action buttons use POST by default
        if path == "/api/alarmAction":
            self._alarm_action(qs)
            return

        if path == "/api/setTz":
            tz = (qs.get("tz") or [""])[0]
            if not tz:
                self._text(400, "tz fehlt")
                return
            ok = netctl.set_timezone_posix(unquote(tz))
            self._text(200 if ok else 500, "OK" if ok else "fail")
            return

        if path == "/api/setTime":
            try:
                y = int((qs.get("y") or ["0"])[0])
                mo = int((qs.get("mo") or ["0"])[0])
                d = int((qs.get("d") or ["0"])[0])
                h = int((qs.get("h") or ["0"])[0])
                m = int((qs.get("m") or ["0"])[0])
            except ValueError:
                self._text(400, "Parameter fehlen!")
                return
            ok = netctl.set_manual_time(y, mo, d, h, m)
            self._text(200 if ok else 500, "OK" if ok else "fail")
            return

        if path == "/api/brightness":
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "bad json"})
                return
            patch = {
                k: data[k]
                for k in ("day_from", "day_to", "day_pct", "night_pct", "panel_power")
                if k in data
            }
            brightness.save(patch)
            self._json(200, brightness.status())
            return

        if path == "/api/setNtfy":
            # ESP: ?a=&t=&p=
            a = (qs.get("a") or ["0"])[0]
            t = unquote((qs.get("t") or [""])[0])
            p = unquote((qs.get("p") or ["default"])[0])
            ntfy.save({"act": a, "topic": t, "prio": p})
            self._text(200, "OK")
            return

        if path == "/api/setAlarm":
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "bad json"})
                return
            if not isinstance(data, dict):
                self._json(400, {"error": "bad body"})
                return
            saved = alarm_cfg.save(data)
            # Display-App spielt — Lautstärke per Datei, nicht im Web-Prozess setzen
            alarm_cfg.request_live_volume(
                int(saved.get("av", 10)),
                int(saved.get("cv", 10)),
                int(saved.get("tv", 5)),
            )
            self._json(200, saved)
            return

        if path == "/api/testNtfy":
            ok, msg = ntfy.test()
            self._text(200 if ok else 500, "OK" if ok else msg)
            return

        if path == "/api/lang":
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "bad json"})
                return
            lang = i18n.set_lang((data or {}).get("lang"))
            payload = dict(i18n.api_payload())
            payload.update({"ok": True, "lang": lang})
            self._json(200, payload)
            return

        if path == "/api/video":
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "bad json"})
                return
            if data.get("video") is None and (
                "mode" in data or "auto_interval_min" in data
            ):
                if "mode" in data:
                    try:
                        state.set_video_mode(str(data.get("mode")))
                    except ValueError:
                        self._json(400, {"error": "bad mode"})
                        return
                if "auto_interval_min" in data:
                    state.set_auto_interval(data.get("auto_interval_min"))
                st = state.load()
                active, mode = state.resolve_active()
                self._json(
                    200,
                    {
                        "video": active,
                        "video_mode": mode,
                        "auto_interval_min": st.get("auto_interval_min", 60),
                        "theme": themes.get_theme(active),
                        "state": st,
                    },
                )
                return
            name = str(data.get("video", ""))
            try:
                p = state.set_video(name)
                active, mode = state.resolve_active()
                key = state.PUR_ID if state.is_pur(name) else p.name
                self._json(
                    200,
                    {
                        "video": active,
                        "video_mode": mode,
                        "theme": themes.get_theme(key),
                    },
                )
            except FileNotFoundError:
                self._json(404, {"error": f"nicht gefunden: {name}"})
            return

        if path == "/api/theme":
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "bad json"})
                return
            name = str(data.get("video") or data.get("file") or "")
            if not name:
                self._json(400, {"error": "video fehlt"})
                return
            if state.is_pur(name):
                key = state.PUR_ID
            else:
                path_v = config.VID_DIR / Path(name).name
                if not path_v.is_file():
                    self._json(404, {"error": f"nicht gefunden: {name}"})
                    return
                key = path_v.name
            patch = {
                k: data[k]
                for k in (
                    "nick",
                    "hand",
                    "bob",
                    "rod",
                    "pend_bg",
                    "dial_bg",
                    "numerals",
                )
                if k in data
            }
            t = themes.set_theme(key, patch)
            self._json(200, {"video": key, "theme": t})
            return

        if path == "/api/sd/delete":
            p = (qs.get("path") or [""])[0]
            try:
                ok = fileserver.delete_path(p)
            except Exception:
                ok = False
            self._text(200 if ok else 500, "OK" if ok else "fail")
            return

        if path == "/api/sd/mkdir":
            p = (qs.get("path") or [""])[0]
            try:
                ok = fileserver.mkdir_path(p)
            except Exception:
                ok = False
            self._text(200 if ok else 500, "OK" if ok else "fail")
            return

        if path == "/api/sd/upload":
            d = (qs.get("dir") or ["/"])[0]
            ctype = self.headers.get("Content-Type", "")
            try:
                fname, data = _parse_multipart(ctype, raw)
                fileserver.save_upload(d, fname, data)
                self._text(200, "OK")
            except Exception as e:
                self._text(500, f"FAIL {e}")
            return

        if path == "/api/shutdown":
            # Browser-Hauptseite: ausschalten (shutdown -h now)
            self._json(200, {"ok": True, "msg": "Fahre herunter…"})
            netctl.schedule_shutdown()
            return

        if netctl.ap_active():
            self._redirect(_public_portal())
            return
        self._json(404, {"error": "not found"})

    def do_PUT(self) -> None:
        self.do_POST()


def start_background(host: str = HOST, port: int | None = None) -> ThreadingHTTPServer:
    if port is None:
        port = _web_port()
    os.environ["TRAUMUHR_WEB_PORT"] = str(port)

    class _Server(ThreadingHTTPServer):
        allow_reuse_address = True

    httpd = _Server((host, port), _Handler)
    t = threading.Thread(target=httpd.serve_forever, name="traumuhr-web", daemon=True)
    t.start()
    return httpd
