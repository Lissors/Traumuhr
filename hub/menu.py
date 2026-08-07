"""Hauptmenü Portrait 600×1024 — Traumuhr | Music | WiFi | Shutdown."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

# Kiosk: unsichtbarer System-Cursor (labwc/Wayland)
os.environ["XCURSOR_THEME"] = "traum-invisible"
os.environ["XCURSOR_SIZE"] = "32"

import tkinter as tk

SCREEN_W = 600
SCREEN_H = 1024

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from traumuhr import i18n  # noqa: E402

TRAUMUHR_DIR = Path(os.environ.get("TRAUMUHR_DIR", str(REPO)))
MULTIMEDIA_DIR = Path(
    os.environ.get("MULTIMEDIA_DIR", str(REPO / "multimedia"))
)
TRAUMUHR_PYTHON = os.environ.get("TRAUMUHR_PYTHON", "/usr/bin/python3")

EXIT_TO_HUB = 10

BTN_BLUE = "#1565c0"
BTN_BLUE_ACTIVE = "#1976d2"
PORTRAIT_PATH = Path(__file__).resolve().parent / "assets" / "portrait.png"
WLAN_POLL_MS = 3000
LAUNCH_TARGET_FLAG = Path(
    os.environ.get(
        "TRAUM_LAUNCH_TARGET",
        "/run/user/1000/traum-launch-target",
    )
)
LAUNCH_POLL_MS = 1000
# Keine Auswahl im Menü → nach dieser Zeit Traumuhr (Uhr) starten
IDLE_AUTO_TRAUMUHR_MS = int(
    float(os.environ.get("TRAUM_MENU_IDLE_S", "60")) * 1000
)


def wifi_status_text(lang: str | None = None) -> str:
    """Kompakter Netzstatus via nmcli."""
    lang = i18n.normalize_lang(lang or i18n.get_lang())
    try:
        r = subprocess.run(
            ["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        lines = (r.stdout or "").strip().splitlines()
    except Exception:
        return i18n.t("hub.net.unknown", lang)

    wifi_dev = None
    for line in lines:
        parts = line.split(":")
        if len(parts) < 4:
            continue
        dev, typ, state, conn = parts[0], parts[1], parts[2], parts[3]
        if typ != "wifi":
            continue
        wifi_dev = dev
        if state == "connected" and conn:
            if conn in ("Traumuhr-AP",) or "AP" in conn:
                return i18n.t("hub.net.ap", lang)
            ip = _device_ipv4(dev)
            label = i18n.t("hub.net.wifi", lang)
            if ip:
                return f"{label}: {conn} · {ip}"
            return f"{label}: {conn}"
        if state == "disconnected":
            return i18n.t("hub.net.disconnected", lang)
    if wifi_dev:
        return i18n.t("hub.net.not_connected", lang)
    return i18n.t("hub.net.no_device", lang)


def _device_ipv4(dev: str) -> str:
    try:
        r = subprocess.run(
            ["nmcli", "-t", "-f", "IP4.ADDRESS", "device", "show", dev],
            capture_output=True,
            text=True,
            timeout=5,
        )
        for line in (r.stdout or "").splitlines():
            if line.startswith("IP4.ADDRESS"):
                _, _, val = line.partition(":")
                return val.split("/")[0].strip()
    except Exception:
        pass
    return ""


class HubMenu:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Traumuhr")
        self.root.geometry(f"{SCREEN_W}x{SCREEN_H}")
        self.root.minsize(SCREEN_W, SCREEN_H)
        self.root.configure(bg="#ffffff")
        if "--fullscreen" in sys.argv or os.environ.get("HUB_FULLSCREEN") == "1":
            try:
                self.root.attributes("-fullscreen", True)
            except tk.TclError:
                pass

        self._portrait_img: tk.PhotoImage | None = None
        self._wlan_var = tk.StringVar(value="…")
        self._idle_after_id: str | None = None
        self._lang = i18n.get_lang()
        self._btn_mm: tk.Button | None = None
        self._btn_wlan: tk.Button | None = None
        self._btn_off: tk.Button | None = None
        self._btn_lang: tk.Button | None = None
        try:
            self.root.configure(cursor="none")
        except tk.TclError:
            pass
        self._build()
        self._apply_lang()
        self.root.bind("<Escape>", lambda _e: self.root.destroy())
        self._schedule_wlan_poll()
        self._schedule_launch_poll()
        self._arm_idle_auto_traumuhr()

    def _load_portrait(self) -> tk.PhotoImage | None:
        """Portrait wie Handy-Hauptmenü: hochkantiges Oval auf weißem Grund."""
        if not PORTRAIT_PATH.is_file():
            return None
        try:
            from PIL import Image, ImageDraw, ImageTk

            # Verhältnis ~ wie Web (160×200), für 600px-Display etwas größer
            ow, oh = 220, 275
            im = Image.open(PORTRAIT_PATH).convert("RGBA")
            sw, sh = im.size
            scale = max(ow / sw, oh / sh)
            nw = max(ow, int(sw * scale + 0.5))
            nh = max(oh, int(sh * scale + 0.5))
            try:
                resample = Image.Resampling.LANCZOS
            except AttributeError:
                resample = Image.LANCZOS  # type: ignore[attr-defined]
            im = im.resize((nw, nh), resample)
            left = max(0, (nw - ow) // 2)
            top = 0  # object-position: center top
            im = im.crop((left, top, left + ow, min(top + oh, nh)))
            if im.size != (ow, oh):
                pad = Image.new("RGBA", (ow, oh), (255, 255, 255, 255))
                pad.paste(im, (0, 0))
                im = pad

            mask = Image.new("L", (ow, oh), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, ow - 1, oh - 1), fill=255)
            out = Image.new("RGBA", (ow, oh), (255, 255, 255, 255))
            out.paste(im, (0, 0), mask)
            return ImageTk.PhotoImage(out)
        except Exception:
            try:
                return tk.PhotoImage(file=str(PORTRAIT_PATH))
            except tk.TclError:
                return None

    def _build(self) -> None:
        bg, fg = "#ffffff", "#111111"
        top = tk.Frame(self.root, bg=bg)
        top.pack(fill=tk.BOTH, expand=True, padx=28, pady=(24, 8))

        tk.Label(
            top,
            text="Traumuhr",
            font=("Segoe UI", 34, "bold"),
            bg=bg,
            fg=fg,
        ).pack(pady=(36, 12))

        tk.Label(
            top,
            textvariable=self._wlan_var,
            font=("Segoe UI", 13),
            bg=bg,
            fg="#444444",
            wraplength=520,
            justify=tk.CENTER,
        ).pack(pady=(0, 20))

        btn_kw = dict(
            font=("Segoe UI", 20, "bold"),
            width=18,
            height=2,
            fg="white",
            bg=BTN_BLUE,
            activebackground=BTN_BLUE_ACTIVE,
            activeforeground="white",
            relief=tk.FLAT,
            cursor="none",
        )
        tk.Button(
            top, text="Traumuhr", command=self._start_traumuhr, **btn_kw
        ).pack(pady=10)
        self._btn_mm = tk.Button(
            top,
            text="Music",
            command=self._start_multimedia,
            **btn_kw,
        )
        self._btn_mm.pack(pady=10)
        self._btn_wlan = tk.Button(
            top, text="WiFi", command=self._start_wlan, **btn_kw
        )
        self._btn_wlan.pack(pady=10)
        self._btn_off = tk.Button(
            top, text="Ausschalten", command=self._shutdown, **btn_kw
        )
        self._btn_off.pack(pady=10)
        lang_kw = dict(btn_kw)
        lang_kw.update(height=1, font=("Segoe UI", 16, "bold"), bg="#455a64")
        self._btn_lang = tk.Button(
            top, text="English", command=self._toggle_lang, **lang_kw
        )
        self._btn_lang.pack(pady=(18, 10))

        self._portrait_img = self._load_portrait()
        if self._portrait_img is not None:
            foot = tk.Frame(self.root, bg=bg)
            foot.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 16))
            tk.Label(
                foot,
                image=self._portrait_img,
                bg=bg,
                borderwidth=0,
                highlightthickness=0,
            ).pack()

    def _apply_lang(self) -> None:
        self._lang = i18n.get_lang()
        # Music / WiFi: feste Produktnamen (nicht übersetzen)
        if self._btn_mm is not None:
            self._btn_mm.configure(text="Music")
        if self._btn_wlan is not None:
            self._btn_wlan.configure(text="WiFi")
        if self._btn_off is not None:
            self._btn_off.configure(text=i18n.t("hub.shutdown", self._lang))
        if self._btn_lang is not None:
            self._btn_lang.configure(text=i18n.t("lang.toggle", self._lang))
        try:
            self._wlan_var.set(wifi_status_text(self._lang))
        except Exception:
            pass

    def _toggle_lang(self) -> None:
        self._cancel_idle_auto()
        nxt = "en" if i18n.get_lang() == "de" else "de"
        i18n.set_lang(nxt)
        self._apply_lang()
        self._arm_idle_auto_traumuhr()

    def _arm_wlan_poll(self) -> None:
        try:
            self.root.after(WLAN_POLL_MS, self._schedule_wlan_poll)
        except tk.TclError:
            pass

    def _schedule_wlan_poll(self) -> None:
        def work() -> None:
            try:
                text = wifi_status_text(self._lang)
            except Exception:
                text = i18n.t("hub.net.unknown", self._lang)

            def apply() -> None:
                try:
                    self._wlan_var.set(text)
                except tk.TclError:
                    pass
                self._arm_wlan_poll()

            try:
                self.root.after(0, apply)
            except tk.TclError:
                # Fenster withdrawn (Child-App) — Kette nicht abreißen
                self._arm_wlan_poll()

        threading.Thread(target=work, daemon=True).start()

    def _ensure_fullscreen(self) -> None:
        """labwc/Xwayland: nach deiconify sonst wieder Titelleiste (∨ ∧ X)."""
        if "--fullscreen" not in sys.argv and os.environ.get("HUB_FULLSCREEN") != "1":
            return
        try:
            self.root.attributes("-fullscreen", False)
        except tk.TclError:
            pass
        try:
            self.root.attributes("-fullscreen", True)
            self.root.geometry(f"{SCREEN_W}x{SCREEN_H}+0+0")
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            pass

    def _restore_after_child(self) -> None:
        try:
            self.root.deiconify()
        except tk.TclError:
            pass
        self._ensure_fullscreen()
        self._apply_lang()
        # WLAN-Poll neu anstoßen (kann während withdraw abgerissen sein)
        self._schedule_wlan_poll()
        self._schedule_launch_poll()
        self._arm_idle_auto_traumuhr()

    def _cancel_idle_auto(self) -> None:
        aid = self._idle_after_id
        self._idle_after_id = None
        if not aid:
            return
        try:
            self.root.after_cancel(aid)
        except Exception:
            pass

    def _arm_idle_auto_traumuhr(self) -> None:
        """Nach IDLE_AUTO_TRAUMUHR_MS ohne Auswahl → Uhr starten."""
        self._cancel_idle_auto()
        if IDLE_AUTO_TRAUMUHR_MS <= 0:
            return
        try:
            self._idle_after_id = self.root.after(
                IDLE_AUTO_TRAUMUHR_MS, self._idle_start_traumuhr
            )
        except tk.TclError:
            self._idle_after_id = None

    def _idle_start_traumuhr(self) -> None:
        self._idle_after_id = None
        # Nur wenn Menü sichtbar (nicht während Child-App)
        try:
            if self.root.state() != "normal":
                return
        except tk.TclError:
            return
        self._start_traumuhr()

    def _read_launch_target(self) -> str | None:
        """Handy-Launcher: traum-launch-target."""
        try:
            if LAUNCH_TARGET_FLAG.is_file():
                raw = LAUNCH_TARGET_FLAG.read_text(encoding="utf-8").strip().lower()
                try:
                    LAUNCH_TARGET_FLAG.unlink()
                except OSError:
                    pass
                if raw in ("traumuhr", "multimedia", "menu"):
                    return raw
        except Exception:
            pass
        return None

    def _schedule_launch_poll(self) -> None:
        """Handy/VPN: Flag von hub_launcher → App / Menü."""
        try:
            target = self._read_launch_target()
            if target == "traumuhr":
                self._start_traumuhr()
                return
            if target == "multimedia":
                self._start_multimedia()
                return
            if target == "menu":
                # Child vom Handy beendet — Fullscreen/Netz wiederherstellen
                self._ensure_fullscreen()
                self._schedule_wlan_poll()
                self._arm_idle_auto_traumuhr()
        except Exception:
            pass
        try:
            self.root.after(LAUNCH_POLL_MS, self._schedule_launch_poll)
        except tk.TclError:
            pass

    def _run(self, args: list[str], cwd: Path, label: str) -> None:
        if not cwd.is_dir():
            return
        self._cancel_idle_auto()
        self.root.withdraw()
        try:
            env = os.environ.copy()
            if "--fullscreen" in sys.argv:
                env["HUB_CHILD_FULLSCREEN"] = "1"
            subprocess.call(args, cwd=str(cwd), env=env)
        except Exception:
            pass
        finally:
            self._restore_after_child()

    def _start_traumuhr(self) -> None:
        # Nie zwei Display-Instanzen (sonst doppelter Sekundentick)
        subprocess.run(
            ["pkill", "-f", r"[-]m traumuhr($| )"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        py = TRAUMUHR_PYTHON if Path(TRAUMUHR_PYTHON).is_file() else sys.executable
        args = [py, "-m", "traumuhr"]
        if "--fullscreen" not in sys.argv:
            args.append("--windowed")
        self._run(args, TRAUMUHR_DIR, "Traumuhr")

    def _start_wlan(self) -> None:
        """Lokale Hub-WLAN-Seite (wifi_web :8085) im Chromium-App-Fenster."""
        subprocess.run(
            ["pkill", "-f", "traum-chromium-wlan"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        url = os.environ.get(
            "HUB_WIFI_URL", "http://127.0.0.1:8085/wlan?local=1"
        )
        for cmd in (
            [
                "chromium",
                "--password-store=basic",
                "--user-data-dir=/tmp/traum-chromium-wlan",
                "--class=traum-chromium-wlan",
                f"--app={url}",
                "--window-size=600,1024",
                "--window-position=0,0",
            ],
            [
                "chromium-browser",
                "--password-store=basic",
                "--user-data-dir=/tmp/traum-chromium-wlan",
                f"--app={url}",
            ],
            ["firefox", "-new-window", url],
        ):
            try:
                self._run(cmd, REPO, "WLAN")
                return
            except Exception:
                continue

    def _start_multimedia(self) -> None:
        # Alte Chromium-Kiosk-Reste weg (sonst kein neues Fenster am Screen)
        subprocess.run(
            ["pkill", "-f", "traum-chromium-mm"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        session = MULTIMEDIA_DIR / "session.py"
        script = MULTIMEDIA_DIR / "launch_kiosk.sh"
        if session.is_file():
            args = [sys.executable, str(session)]
            self._run(args, MULTIMEDIA_DIR, "Multimedia")
        elif script.is_file():
            self._run(["bash", str(script)], MULTIMEDIA_DIR, "Multimedia")
        else:
            url = os.environ.get("MYMPD_URL", "http://127.0.0.1:8081/")
            for cmd in (
                ["chromium", "--kiosk", "--password-store=basic", "--app=" + url],
                ["chromium-browser", "--kiosk", "--app=" + url],
                ["firefox", "-kiosk", url],
            ):
                try:
                    self._run(
                        cmd,
                        MULTIMEDIA_DIR if MULTIMEDIA_DIR.is_dir() else REPO,
                        "Multimedia",
                    )
                    break
                except Exception:
                    continue
        subprocess.run(
            ["pkill", "-f", "traum-chromium-mm"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        subprocess.run(
            ["mpc", "--quiet", "stop"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        # Zurück aus Multimedia → Spotify Connect trennen
        for url in (
            "http://127.0.0.1:8081/traum/clear",
            "http://127.0.0.1:8099/clear",
        ):
            try:
                with urllib.request.urlopen(url, timeout=2) as r:
                    r.read()
                break
            except Exception:
                continue

    def _shutdown(self) -> None:
        self._cancel_idle_auto()
        for cmd in (
            ["systemctl", "poweroff"],
            ["sudo", "-n", "systemctl", "poweroff"],
            ["sudo", "-n", "shutdown", "-h", "now"],
        ):
            try:
                subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except Exception:
                continue


def main() -> int:
    root = tk.Tk()
    HubMenu(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
