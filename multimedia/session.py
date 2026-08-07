"""Exklusiv-Multimedia: myMPD Vollbild-Kiosk + Zurück / 3× Tippen → Hub."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

# Kiosk: unsichtbarer System-Cursor (labwc/Wayland + Chromium)
os.environ["XCURSOR_THEME"] = "traum-invisible"
os.environ["XCURSOR_SIZE"] = "32"

import tkinter as tk

REPO = Path(__file__).resolve().parent.parent
MM = Path(__file__).resolve().parent
MYMPD_URL = os.environ.get("MYMPD_URL", "http://127.0.0.1:8081")
TRIPLE_WINDOW_S = 0.55
TAP_DEBOUNCE_S = 0.12
# Kleiner Zurück-Chip oben rechts — kein voller blauer Streifen
CHIP_W = 96
CHIP_H = 40
SCREEN_W = 600
CHIP_X = SCREEN_W - CHIP_W - 10
CHIP_Y = 8
LOG = Path("/tmp/traum_multimedia.log")
PROFILE = Path("/tmp/traum-chromium-mm")


def _log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except OSError:
        pass


def _wayland_env(env: dict[str, str] | None = None) -> dict[str, str]:
    e = os.environ.copy() if env is None else env
    e["XCURSOR_THEME"] = "traum-invisible"
    e["XCURSOR_SIZE"] = "32"
    e.setdefault("XDG_RUNTIME_DIR", "/run/user/1000")
    runtime = Path(e["XDG_RUNTIME_DIR"])
    wd = e.get("WAYLAND_DISPLAY", "wayland-0")
    if not (runtime / wd).exists():
        for cand in ("wayland-0", "wayland-1"):
            if (runtime / cand).exists():
                e["WAYLAND_DISPLAY"] = cand
                break
    else:
        e["WAYLAND_DISPLAY"] = wd
    return e


def _kill_old_chromium() -> None:
    """Alte Instanz beenden — sonst: ‚Wird in einer aktuellen Browsersitzung geöffnet‘."""
    subprocess.run(
        ["pkill", "-f", "traum-chromium-mm"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    subprocess.run(
        ["pkill", "-f", "chromium.*127.0.0.1:8081"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    time.sleep(0.4)
    # Singleton-Lock entfernen (verhindert Soft-Handoff an tote Session)
    for name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        try:
            (PROFILE / name).unlink(missing_ok=True)
        except OSError:
            pass
    _log("killed old chromium / cleared singleton")


def _ensure_stack() -> None:
    env = _wayland_env()
    music = REPO / "assets" / "music"
    music.mkdir(parents=True, exist_ok=True)
    (MM / "playlists").mkdir(parents=True, exist_ok=True)
    (MM / "mpd").mkdir(parents=True, exist_ok=True)

    subprocess.run(
        ["systemctl", "--user", "start", "traumuhr-mpd"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
        env=env,
    )
    conf = MM / "mpd.conf"
    r = subprocess.run(
        ["systemctl", "--user", "is-active", "traumuhr-mpd"],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if (r.stdout or "").strip() != "active" and conf.is_file():
        subprocess.run(
            ["mpd", str(conf)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            env=env,
        )

    subprocess.run(
        ["sudo", "-n", "/usr/local/sbin/traumuhr-usb-music.sh", "auto"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    # USB-Mount kurz abwarten
    for _ in range(10):
        if Path("/mnt/traumuhr-usb").is_mount():
            break
        time.sleep(0.3)
    subprocess.run(
        ["mpc", "--quiet", "update"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
        env=env,
    )
    # USB-Wiedergabe starten (Zufall); Fallback gesamte Bibliothek
    shuffle = MM / "shuffle_all.sh"
    if shuffle.is_file():
        r = subprocess.run(
            ["bash", str(shuffle)],
            capture_output=True,
            text=True,
            check=False,
            env=env,
            timeout=90,
        )
        _log(
            "usb/shuffle: "
            + ((r.stdout or "") + (r.stderr or "")).strip().replace("\n", " ")
            + f" rc={r.returncode}"
        )
    subprocess.run(
        ["sudo", "-n", "systemctl", "start", "mympd"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )

    urls = [MYMPD_URL, "http://127.0.0.1:8081/", "http://127.0.0.1/media/"]
    for _ in range(50):
        for url in urls:
            try:
                r = subprocess.run(
                    ["curl", "-sf", "-o", "/dev/null", url],
                    capture_output=True,
                    timeout=2,
                    check=False,
                )
                if r.returncode == 0:
                    os.environ["MYMPD_URL"] = url.rstrip("/") + (
                        "/" if url.endswith("/") or "media" in url else ""
                    )
                    # normalisieren
                    if not url.endswith("/") and "8081" in url:
                        os.environ["MYMPD_URL"] = "http://127.0.0.1:8081/"
                    _log(f"mympd ok {os.environ['MYMPD_URL']}")
                    return
            except Exception:
                pass
        time.sleep(0.2)
    _log("mympd wait timeout")


def _write_chromium_prefs() -> None:
    """Translate-Bubble + andere Chrome-UI aus (Prefs überleben Flags)."""
    import json

    default = PROFILE / "Default"
    default.mkdir(parents=True, exist_ok=True)
    prefs_path = default / "Preferences"
    prefs: dict = {}
    if prefs_path.is_file():
        try:
            prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
        except Exception:
            prefs = {}
    prefs.setdefault("translate", {})["enabled"] = False
    prefs.setdefault("browser", {})["enable_spellchecking"] = False
    prefs.setdefault("intl", {})["accept_languages"] = "de-DE,de,en-US,en"
    prefs.setdefault("profile", {}).setdefault("content_settings", {}).setdefault(
        "exceptions", {}
    )
    # Keine „Seite übersetzen?“-Prompts
    prefs["translate_blocked_languages"] = ["de", "en"]
    try:
        prefs_path.write_text(json.dumps(prefs, separators=(",", ":")), encoding="utf-8")
    except OSError as e:
        _log(f"prefs write fail: {e}")


def _browser_cmd(url: str) -> list[str] | None:
    for bin_name in ("chromium", "chromium-browser"):
        path = subprocess.run(
            ["bash", "-lc", f"command -v {bin_name}"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if not path:
            continue
        PROFILE.mkdir(parents=True, exist_ok=True)
        _write_chromium_prefs()
        return [
            path,
            f"--user-data-dir={PROFILE}",
            "--no-first-run",
            "--no-default-browser-check",
            "--noerrdialogs",
            "--disable-infobars",
            "--disable-session-crashed-bubble",
            "--disable-translate",
            "--disable-features=Translate,TranslateUI,LanguageSettings,AutoTranslate",
            "--lang=de",
            "--accept-lang=de-DE,de",
            "--check-for-update-interval=31536000",
            "--password-store=basic",
            "--ozone-platform=wayland",
            "--enable-features=UseOzonePlatform",
            # eigener Prozess, kein Reuse
            "--new-window",
            "--kiosk",
            "--start-fullscreen",
            f"--app={url}",
        ]
    path = subprocess.run(
        ["bash", "-lc", "command -v firefox"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if path:
        return [path, "-kiosk", url]
    return None


class MultimediaSession:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self._browser: subprocess.Popen | None = None
        self._tap_times: list[float] = []
        self._last_tap = 0.0
        self._url = os.environ.get("MYMPD_URL", "http://127.0.0.1:8081/")
        if not self._url.endswith("/"):
            self._url += "/"
        self.root.title("Multimedia")
        # Unsichtbarer Session-Root: Zurück liegt als Icon in myMPD-Nav (traumNavBack)
        self.root.configure(bg="#1a1e22", cursor="none")
        self.root.geometry("1x1+-100+-100")
        try:
            self.root.overrideredirect(True)
        except tk.TclError:
            pass
        try:
            self.root.config(cursor="none")
        except tk.TclError:
            pass
        try:
            self.root.withdraw()
        except tk.TclError:
            pass

        # Dummy für Status-Updates in _start_browser / _watch_browser
        self._btn = tk.Label(self.root, text="")
        self._hint = self._btn

        self.root.bind_all("<Escape>", lambda _e: self._exit())
        self.root.protocol("WM_DELETE_WINDOW", self._exit)
        self.root.after(50, self._start_browser)
        self.root.after(1000, self._watch_browser)

    def _start_browser(self) -> None:
        _kill_old_chromium()
        cmd = _browser_cmd(self._url)
        if not cmd:
            self._btn.config(text="Fehler")
            _log("no browser binary")
            return
        env = _wayland_env()
        _log(f"start {' '.join(cmd)} wayland={env.get('WAYLAND_DISPLAY')}")
        try:
            logf = LOG.open("a", encoding="utf-8")
            self._browser = subprocess.Popen(
                cmd,
                stdout=logf,
                stderr=subprocess.STDOUT,
                env=env,
                start_new_session=True,
            )
            # kurz warten: Soft-Handoff endet sofort mit 0
            time.sleep(0.8)
            if self._browser.poll() is not None:
                _log(f"browser died immediately code={self._browser.returncode} — retry")
                _kill_old_chromium()
                time.sleep(0.5)
                self._browser = subprocess.Popen(
                    cmd,
                    stdout=logf,
                    stderr=subprocess.STDOUT,
                    env=env,
                    start_new_session=True,
                )
                time.sleep(0.8)
            if self._browser.poll() is None:
                self._btn.config(text="Zurück")
                _log(f"browser pid={self._browser.pid}")
            else:
                self._btn.config(text="Fehler")
                _log(f"browser failed again code={self._browser.returncode}")
        except Exception as e:
            _log(f"browser start fail: {e}")
            self._btn.config(text="Fehler")

    def _watch_browser(self) -> None:
        if self._browser is not None and self._browser.poll() is not None:
            code = self._browser.returncode
            _log(f"browser exited code={code}")
            self._btn.config(text="Zurück")
            return
        try:
            self.root.after(1000, self._watch_browser)
        except tk.TclError:
            pass

    def _keep_bar_on_top(self) -> None:
        try:
            self.root.attributes("-topmost", True)
            self.root.lift()
            self.root.after(1200, self._keep_bar_on_top)
        except tk.TclError:
            pass

    def _on_tap(self, event=None) -> None:
        w = getattr(event, "widget", None) if event is not None else None
        if isinstance(w, tk.Button):
            return
        now = time.monotonic()
        if (now - self._last_tap) < TAP_DEBOUNCE_S:
            return
        self._last_tap = now
        self._tap_times = [t for t in self._tap_times if (now - t) <= TRIPLE_WINDOW_S]
        self._tap_times.append(now)
        if len(self._tap_times) >= 3:
            self._tap_times.clear()
            self._exit()

    def _disconnect_spotify(self) -> None:
        """Zurück → Spotify Connect zwangsgetrennt (wie /traum/clear)."""
        for url in (
            "http://127.0.0.1:8081/traum/clear",
            "http://127.0.0.1:8099/clear",
        ):
            try:
                with urllib.request.urlopen(url, timeout=2) as r:
                    r.read()
                _log(f"spotify clear via {url}")
                return
            except Exception as e:
                _log(f"spotify clear fail {url}: {e}")
        # Fallback: raspotify direkt neu starten
        env = _wayland_env()
        try:
            subprocess.run(
                ["systemctl", "--user", "restart", "raspotify.service"],
                env=env,
                timeout=15,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            _log("spotify clear via systemctl restart raspotify")
        except Exception as e:
            _log(f"spotify systemctl fail: {e}")

    def _exit(self) -> None:
        _log("exit session")
        self._disconnect_spotify()
        if self._browser is not None and self._browser.poll() is None:
            try:
                os.killpg(self._browser.pid, signal.SIGTERM)
            except Exception:
                try:
                    self._browser.terminate()
                except Exception:
                    pass
            try:
                self._browser.wait(timeout=2)
            except Exception:
                try:
                    os.killpg(self._browser.pid, signal.SIGKILL)
                except Exception:
                    pass
        self._browser = None
        _kill_old_chromium()
        subprocess.run(
            ["mpc", "--quiet", "stop"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main() -> int:
    try:
        LOG.write_text(
            f"==== {time.strftime('%Y-%m-%d %H:%M:%S')} multimedia ====\n",
            encoding="utf-8",
        )
    except OSError:
        pass
    _ensure_stack()
    root = tk.Tk()
    MultimediaSession(root)
    root.mainloop()
    subprocess.run(
        ["mpc", "--quiet", "stop"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
