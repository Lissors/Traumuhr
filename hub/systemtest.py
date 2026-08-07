"""Systemtest nach Intro: RAM, SD, bekanntes WLAN (+ Zeit), sonst AP-Erklärung.

PC:  python hub/systemtest.py
Pi:  python hub/systemtest.py --fullscreen

WLAN-Passwort: nur kurz aus assets/wifi.json via netctl — nie anzeigen, nie loggen.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import tkinter as tk
from tkinter import font as tkfont

SCREEN_W = 600
SCREEN_H = 1024
BG_RGB = (248, 246, 242)
BG_HEX = "#f8f6f2"
INK = (28, 26, 22)
OK = (46, 125, 50)
BAD = (180, 50, 50)
TRACK = (220, 214, 204)
BLUE = (21, 101, 192)

HUB_DIR = Path(__file__).resolve().parent
REPO = HUB_DIR.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

BAR_FILL_S = 2.2
STAGGER_S = 0.55
# Sanftes Einblenden der gesamten Check-UI
FADE_IN_S = 4.2
# Nach erfolgreichem WLAN+Zeit mindestens so lange lesbar
HOLD_OK_S = 4.2
MIN_BARS_S = 5.5
# WLAN da → timesyncd anstoßen, dann erst auf NTPSynchronized warten
NTP_WAIT_S = 15.0
NTP_POLL_S = 0.35
_NTP_HELPER = "/usr/local/sbin/traumuhr-ntp-sync"

# Exit-Codes für pi_kiosk.sh
EXIT_MENU = 0
EXIT_CLOCK = 20

# Flag: Uhr/Menü sollen AP nicht sofort wieder durch STA-Versuch kippen
KEEP_AP_FLAG = Path(
    os.environ.get("TRAUM_KEEP_AP_FLAG", "/run/user/1000/traum-boot-keep-ap")
)


def _mark_keep_ap() -> None:
    try:
        KEEP_AP_FLAG.parent.mkdir(parents=True, exist_ok=True)
        KEEP_AP_FLAG.write_text("1\n", encoding="utf-8")
    except Exception:
        pass


@dataclass
class Check:
    key: str
    label: str
    detail: str = "…"
    ok: bool | None = None
    target: float = 0.0
    done_at: float = 0.0


@dataclass
class NetUi:
    """Sichtbare WLAN-/Zeit-Schritte (ohne Passwort)."""
    lines: list[str] = field(default_factory=list)
    phase: str = "idle"  # idle|search|connect|ok|fail|ap|time
    ssid: str = ""
    ip: str = ""
    time_note: str = ""
    done_ok: bool = False
    show_ap: bool = False
    busy: bool = False


@dataclass
class State:
    checks: list[Check] = field(default_factory=list)
    net: NetUi = field(default_factory=NetUi)
    lock: threading.Lock = field(default_factory=threading.Lock)
    bars_done: bool = False


def _ease(t: float) -> float:
    """Smootherstep — weicher Anlauf als klassisches Smoothstep."""
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _set_net(state: State, **kwargs) -> None:
    with state.lock:
        for k, v in kwargs.items():
            setattr(state.net, k, v)


def _push_line(state: State, text: str) -> None:
    with state.lock:
        state.net.lines.append(text)
        # max 6 Zeilen
        state.net.lines = state.net.lines[-6:]


def _probe_ram() -> tuple[bool, str, float]:
    try:
        info = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if ":" not in line:
                continue
            k, _, v = line.partition(":")
            parts = v.split()
            if parts:
                info[k] = int(parts[0])
        total = info.get("MemTotal", 0)
        avail = info.get("MemAvailable", info.get("MemFree", 0))
        if total <= 0:
            return False, "RAM: unknown", 0.0
        used = max(0, total - avail)
        pct_free = avail / total
        ok = pct_free >= 0.12
        frac = max(0.15, min(1.0, pct_free * 1.15))
        return ok, f"RAM {used // 1024} / {total // 1024} MB used", frac
    except Exception as e:
        return False, f"RAM: {e}", 0.0


def _probe_sd() -> tuple[bool, str, float]:
    try:
        repo_ok = REPO.is_dir() and (REPO / "hub").is_dir()
        st = os.statvfs(str(REPO if REPO.is_dir() else "/"))
        free_gb = (st.f_bavail * st.f_frsize) / (1024**3)
        total_gb = (st.f_blocks * st.f_frsize) / (1024**3)
        ok = repo_ok and free_gb > 0.2
        frac = max(0.2, min(1.0, free_gb / max(1.0, total_gb * 0.5)))
        if not repo_ok:
            return False, "SD: repo missing", 0.2
        return ok, f"SD ready · {free_gb:.1f} GB free", frac
    except Exception as e:
        return False, f"SD: {e}", 0.0


def _ntp_synced() -> bool:
    try:
        r = subprocess.run(
            ["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return (r.stdout or "").strip().lower() == "yes"
    except Exception:
        return False


def _replace_last_line(state: State, text: str) -> None:
    with state.lock:
        if state.net.lines:
            state.net.lines[-1] = text
        else:
            state.net.lines.append(text)


def _kick_ntp() -> None:
    """timesyncd nach WLAN neu anbinden — braucht Helper (sudoers)."""
    try:
        r = subprocess.run(
            ["sudo", "-n", _NTP_HELPER],
            capture_output=True,
            text=True,
            timeout=18,
            check=False,
        )
        if r.returncode == 0:
            return
    except Exception:
        pass
    # Fallback ohne Helper: nur set-ntp (kein systemctl — nicht in sudoers)
    try:
        subprocess.run(
            ["sudo", "-n", "timedatectl", "set-ntp", "true"],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
    except Exception:
        pass


def _sync_time(state: State) -> bool:
    """WLAN ist da → NTP anstoßen, warten und Status anzeigen."""
    _set_net(state, phase="time", busy=True)
    _push_line(state, "Waiting for internet time…")
    # Wichtig: restart erst NACH WLAN. Sonst hängt timesyncd im 30s-Backoff
    # (ConnectionRetrySec) und 15–20s Warten reicht nicht.
    _kick_ntp()

    t0 = time.perf_counter()
    while time.perf_counter() - t0 < NTP_WAIT_S:
        if _ntp_synced():
            note = time.strftime("Time OK · %Y-%m-%d %H:%M")
            _replace_last_line(state, note)
            _set_net(state, time_note=note)
            return True
        left = max(0, int(math.ceil(NTP_WAIT_S - (time.perf_counter() - t0))))
        _replace_last_line(state, f"Waiting for internet time… (~{left}s)")
        _set_net(state, time_note=f"NTP… {left}s")
        time.sleep(NTP_POLL_S)

    note = "No internet time received"
    _replace_last_line(state, note)
    _set_net(state, time_note=note)
    return False


def _wlan_ok(state: State, ssid: str, ip: str) -> bool:
    _set_net(state, ip=ip, phase="ok", ssid=ssid)
    if ip:
        _push_line(state, f"Connected · IP: {ip}")
    else:
        _push_line(state, f'Connected to "{ssid}"')
    # done_ok erst nach NTP-Versuch — UI zeigt die Wartezeit
    _sync_time(state)
    _set_net(state, done_ok=True, busy=False, phase="ok")
    return True


def _wlan_known_flow(state: State, *, force_try: bool = False) -> bool:
    """Bekanntes WLAN testen — schnell, ohne endlose Suche wenn AP schon läuft."""
    from traumuhr import netctl

    _set_net(state, phase="search", busy=True)
    _push_line(state, "Checking known WiFi…")

    creds = netctl.load_creds()
    ssid = (creds.get("ssid") or "").strip()
    password = creds.get("password") or ""

    if not ssid:
        _push_line(state, "No WiFi credentials saved.")
        password = ""
        _set_net(state, phase="fail", busy=False)
        return False

    _set_net(state, ssid=ssid)

    # Schon im Heimnetz?
    try:
        if netctl.sta_connected():
            cur = (netctl.sta_ssid() or "").strip()
            ip = netctl.sta_ip() or ""
            if cur == ssid or (ip and (not cur or cur == ssid)):
                password = ""
                return _wlan_ok(state, ssid, ip)
    except Exception:
        pass

    # Setup-AP bereits aktiv → nicht minutenlang „suchen“, sofort Setup-UI
    try:
        if netctl.ap_active() and not force_try:
            _push_line(state, "Setup AP already active.")
            password = ""
            _set_net(state, phase="fail", busy=False)
            return False
    except Exception:
        pass

    # SSID nicht in Reichweite → sofort AP (kein langes nmcli up)
    try:
        _push_line(state, f'Scanning for "{ssid}"…')
        if not netctl.ssid_visible(ssid, rescan=True):
            _push_line(state, f'"{ssid}" out of range.')
            password = ""
            _set_net(state, phase="fail", busy=False)
            return False
    except Exception:
        pass

    _set_net(state, phase="connect")
    _push_line(state, f'Connecting to "{ssid}"…')
    ok = False
    try:
        ok = bool(netctl.try_sta_soft(ssid, password, timeout_s=7))
    except Exception:
        ok = False
    finally:
        password = ""

    if ok:
        try:
            ip = netctl.sta_ip() or ""
        except Exception:
            ip = ""
        return _wlan_ok(state, ssid, ip)

    _push_line(state, f'No connection to "{ssid}".')
    _set_net(state, phase="fail", busy=False)
    return False


def _start_ap_mode(state: State) -> None:
    from traumuhr import netctl

    _set_net(state, busy=True, phase="ap")
    _push_line(state, "Starting setup access point…")
    try:
        netctl.start_ap()
    except Exception:
        pass
    # Portal-Adresse aus netctl (kein LAN-IP-Hardcode)
    portal = netctl.portal_url().rstrip("/") + "/wlan"
    ap_ssid = netctl.AP_SSID
    _set_net(
        state,
        show_ap=True,
        busy=False,
        phase="ap",
        lines=[
            f"Access point: {ap_ssid}",
            f"Portal: {portal}",
        ],
    )


def _run_worker(state: State) -> None:
    probes = {"ram": _probe_ram, "sd": _probe_sd}
    t0 = time.perf_counter()
    for i, ch in enumerate(state.checks):
        while time.perf_counter() - t0 < i * STAGGER_S:
            time.sleep(0.02)
        ok, detail, frac = probes[ch.key]()
        with state.lock:
            ch.ok = ok
            ch.detail = detail
            ch.target = frac if ok else max(0.25, frac)
            ch.done_at = time.perf_counter()
    with state.lock:
        state.bars_done = True

    if not _wlan_known_flow(state):
        _start_ap_mode(state)


def _retry_known_wifi(state: State) -> None:
    def _go() -> None:
        _set_net(state, show_ap=False, done_ok=False, lines=[], phase="search")
        # force_try: AP darf kurz runter, kurzer STA-Versuch
        if _wlan_known_flow(state, force_try=True):
            return
        _start_ap_mode(state)

    threading.Thread(target=_go, daemon=True).start()


def _font(size: int):
    from PIL import ImageFont

    for name in ("Georgia.ttf", "DejaVuSans.ttf", "segoeui.ttf", "FreeSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


class SystemTestUI:
    def __init__(self, root: tk.Tk, *, fullscreen: bool) -> None:
        self.root = root
        self.root.title("Traumuhr · Systemtest")
        self.root.geometry(f"{SCREEN_W}x{SCREEN_H}")
        self.root.configure(bg=BG_HEX)
        self.root.minsize(SCREEN_W, SCREEN_H)
        if fullscreen:
            try:
                self.root.attributes("-fullscreen", True)
            except tk.TclError:
                pass
        try:
            self.root.configure(cursor="none")
        except tk.TclError:
            pass

        self._label = tk.Label(self.root, bg=BG_HEX, borderwidth=0)
        self._label.pack(fill=tk.BOTH, expand=True)
        self._photo = None
        self._done = False
        self.exit_code = EXIT_MENU
        self._ok_since: float | None = None
        self._t0 = time.perf_counter()
        self._ap_frame: tk.Frame | None = None
        self._time_status = tk.StringVar(value="")
        now = time.localtime()
        self._y = tk.IntVar(value=now.tm_year)
        self._mo = tk.IntVar(value=now.tm_mon)
        self._d = tk.IntVar(value=now.tm_mday)
        self._h = tk.IntVar(value=now.tm_hour)
        self._mi = tk.IntVar(value=now.tm_min)

        self.state = State(
            checks=[
                Check("ram", "Memory (RAM)"),
                Check("sd", "Storage (SD)"),
            ]
        )
        threading.Thread(target=_run_worker, args=(self.state,), daemon=True).start()

        self.root.bind("<Escape>", self._on_escape)
        self.root.after(33, self._tick)

    def _on_escape(self, _ev=None) -> None:
        with self.state.lock:
            show_ap = self.state.net.show_ap
            ok = self.state.net.done_ok
        if show_ap:
            return  # auf AP-Seite kein stilles Wegdrücken
        if ok and not self._done:
            self._finish(EXIT_MENU)

    def _finish(self, code: int = EXIT_MENU) -> None:
        self._done = True
        self.exit_code = code
        self._hide_ap_panel()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _bump(self, var: tk.IntVar, lo: int, hi: int, delta: int) -> None:
        v = int(var.get()) + delta
        if v < lo:
            v = hi
        if v > hi:
            v = lo
        var.set(v)

    def _apply_manual_time(self) -> None:
        from traumuhr import netctl

        y, mo, d = int(self._y.get()), int(self._mo.get()), int(self._d.get())
        h, mi = int(self._h.get()), int(self._mi.get())
        try:
            # grobe Plausibilität
            time.strptime(f"{y:04d}-{mo:02d}-{d:02d}", "%Y-%m-%d")
        except ValueError:
            self._time_status.set("Invalid date")
            return
        ok = False
        try:
            ok = bool(netctl.set_manual_time(y, mo, d, h, mi))
        except Exception:
            ok = False
        if ok:
            self._time_status.set(f"Time set · {y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}")
        else:
            self._time_status.set("Failed to set time")

    def _retry_wifi_from_ap(self) -> None:
        self._hide_ap_panel()
        try:
            self._label.pack(fill=tk.BOTH, expand=True)
        except tk.TclError:
            pass
        _retry_known_wifi(self.state)

    def _ensure_ap_panel(self) -> None:
        if self._ap_frame is not None:
            return
        from traumuhr import netctl

        # Bild-Label aus, Tk-Formular rein
        try:
            self._label.pack_forget()
        except tk.TclError:
            pass

        fr = tk.Frame(self.root, bg=BG_HEX)
        fr.pack(fill=tk.BOTH, expand=True, padx=28, pady=20)
        title_f = tkfont.Font(family="Segoe UI", size=28, weight="bold")
        body_f = tkfont.Font(family="Segoe UI", size=14)
        btn_f = tkfont.Font(family="Segoe UI", size=15, weight="bold")
        small_f = tkfont.Font(family="Segoe UI", size=12)

        tk.Label(fr, text="Setup mode", font=title_f, bg=BG_HEX, fg="#111111").pack(
            pady=(8, 6)
        )
        portal = netctl.portal_url().rstrip("/") + "/wlan"
        explain = (
            f'AP "{netctl.AP_SSID}" is on (no password).\n'
            f"Connect your phone → portal {portal}\n"
            "or stay on this AP, set the time, and start the clock."
        )
        tk.Label(
            fr,
            text=explain,
            font=body_f,
            bg=BG_HEX,
            fg="#333333",
            justify=tk.LEFT,
            wraplength=520,
        ).pack(anchor="w", pady=(0, 12))

        # --- Zeit ---
        box = tk.Frame(fr, bg=BG_HEX)
        box.pack(fill=tk.X, pady=(4, 8))
        tk.Label(
            box, text="Manual time", font=btn_f, bg=BG_HEX, fg="#111111"
        ).pack(anchor="w")

        row = tk.Frame(box, bg=BG_HEX)
        row.pack(pady=6)

        def _spin(parent, label, var, lo, hi, width=3):
            col = tk.Frame(parent, bg=BG_HEX)
            col.pack(side=tk.LEFT, padx=6)
            tk.Label(col, text=label, font=small_f, bg=BG_HEX, fg="#555").pack()
            tk.Button(
                col,
                text="+",
                font=btn_f,
                width=3,
                command=lambda: self._bump(var, lo, hi, 1),
                cursor="none",
            ).pack()
            tk.Label(
                col,
                textvariable=var,
                font=btn_f,
                bg=BG_HEX,
                fg="#111",
                width=width,
            ).pack(pady=2)
            tk.Button(
                col,
                text="−",
                font=btn_f,
                width=3,
                command=lambda: self._bump(var, lo, hi, -1),
                cursor="none",
            ).pack()

        _spin(row, "Day", self._d, 1, 31)
        _spin(row, "Month", self._mo, 1, 12)
        _spin(row, "Year", self._y, 2020, 2038, width=4)
        _spin(row, "Hour", self._h, 0, 23)
        _spin(row, "Min", self._mi, 0, 59)

        tk.Button(
            box,
            text="Apply time",
            font=btn_f,
            fg="white",
            bg="#2e7d32",
            activebackground="#388e3c",
            activeforeground="white",
            relief=tk.FLAT,
            padx=16,
            pady=10,
            cursor="none",
            command=self._apply_manual_time,
        ).pack(fill=tk.X, pady=(8, 4))
        tk.Label(
            box,
            textvariable=self._time_status,
            font=small_f,
            bg=BG_HEX,
            fg="#1565c0",
        ).pack(anchor="w")

        # --- Aktionen ---
        actions = tk.Frame(fr, bg=BG_HEX)
        actions.pack(fill=tk.X, pady=(16, 0))

        def _btn(text, bg, cmd, active=None):
            tk.Button(
                actions,
                text=text,
                font=btn_f,
                fg="white",
                bg=bg,
                activebackground=active or bg,
                activeforeground="white",
                relief=tk.FLAT,
                padx=14,
                pady=12,
                cursor="none",
                command=cmd,
            ).pack(fill=tk.X, pady=5)

        def _stay_menu() -> None:
            _mark_keep_ap()
            self._finish(EXIT_MENU)

        def _start_clock() -> None:
            _mark_keep_ap()
            self._finish(EXIT_CLOCK)

        _btn("Retry WiFi", "#1565c0", self._retry_wifi_from_ap, "#1976d2")
        _btn("Stay on AP → Menu", "#455a64", _stay_menu, "#546e7a")
        _btn("Start clock", "#6a1b9a", _start_clock, "#7b1fa2")

        self._ap_frame = fr

    def _hide_ap_panel(self) -> None:
        if self._ap_frame is not None:
            try:
                self._ap_frame.destroy()
            except tk.TclError:
                pass
            self._ap_frame = None

    def _to_photo(self, frame):
        try:
            from PIL import ImageTk

            return ImageTk.PhotoImage(frame.convert("RGB"))
        except Exception:
            from io import BytesIO

            buf = BytesIO()
            frame.convert("RGB").save(buf, format="PNG")
            return tk.PhotoImage(data=buf.getvalue())

    def _compose_checks(self, now: float):
        from PIL import Image, ImageDraw

        frame = Image.new("RGBA", (SCREEN_W, SCREEN_H), (*BG_RGB, 255))
        draw = ImageDraw.Draw(frame)
        title_f = _font(36)
        label_f = _font(22)
        detail_f = _font(16)
        line_f = _font(18)
        small_f = _font(14)

        # Gesamte UI sanft einblenden (Alpha)
        ui_a = _ease(min(1.0, max(0.0, (now - self._t0) / FADE_IN_S)))
        a = int(255 * ui_a)
        if a <= 2:
            return self._to_photo(frame)

        title = "System check"
        bbox = draw.textbbox((0, 0), title, font=title_f)
        draw.text(
            ((SCREEN_W - (bbox[2] - bbox[0])) // 2, 72),
            title,
            font=title_f,
            fill=(*INK, a),
        )

        with self.state.lock:
            checks = list(self.state.checks)
            net = NetUi(
                lines=list(self.state.net.lines),
                phase=self.state.net.phase,
                ssid=self.state.net.ssid,
                ip=self.state.net.ip,
                time_note=self.state.net.time_note,
                done_ok=self.state.net.done_ok,
                show_ap=self.state.net.show_ap,
            )

        bar_x, bar_w, bar_h = 64, SCREEN_W - 128, 26
        y0 = 160
        for i, ch in enumerate(checks):
            y = y0 + i * 120
            if ch.ok is None:
                fill = 0.15 + 0.12 * (0.5 + 0.5 * math.sin(now * 3.2 + i))
                color = (160, 150, 140)
                status = "…"
                sc = (140, 130, 120)
            else:
                u = _ease(min(1.0, max(0.0, now - ch.done_at) / BAR_FILL_S))
                fill = ch.target * u
                color = OK if ch.ok else BAD
                status = "OK" if ch.ok else "!"
                sc = color
            draw.text((bar_x, y), ch.label, font=label_f, fill=(*INK, a))
            draw.text(
                (bar_x, y + 32),
                ch.detail,
                font=detail_f,
                fill=(100, 92, 82, a),
            )
            yb = y + 62
            draw.rounded_rectangle(
                (bar_x, yb, bar_x + bar_w, yb + bar_h),
                radius=10,
                fill=(*TRACK, a),
            )
            fw = int(bar_w * max(0.0, min(1.0, fill)))
            if fw > 8:
                draw.rounded_rectangle(
                    (bar_x, yb, bar_x + fw, yb + bar_h),
                    radius=10,
                    fill=(*color, a),
                )
            mb = draw.textbbox((0, 0), status, font=label_f)
            draw.text(
                (bar_x + bar_w - (mb[2] - mb[0]), y),
                status,
                font=label_f,
                fill=(*sc, a),
            )

        # WiFi block
        y = 420
        draw.text((bar_x, y), "WiFi", font=label_f, fill=(*INK, a))
        y += 40
        for line in net.lines:
            draw.text((bar_x, y), line, font=line_f, fill=(60, 55, 48, a))
            y += 32
        if net.phase in ("search", "connect", "time") and not net.done_ok:
            dots = "." * (1 + int(now * 2) % 3)
            draw.text((bar_x, y + 8), dots, font=small_f, fill=(120, 110, 100, a))

        return self._to_photo(frame)

    def _compose_ap(self, now: float):
        from PIL import Image, ImageDraw
        from traumuhr import netctl

        frame = Image.new("RGBA", (SCREEN_W, SCREEN_H), (*BG_RGB, 255))
        draw = ImageDraw.Draw(frame)
        title_f = _font(32)
        body_f = _font(18)
        small_f = _font(15)

        title = "Setup mode"
        bbox = draw.textbbox((0, 0), title, font=title_f)
        draw.text(
            ((SCREEN_W - (bbox[2] - bbox[0])) // 2, 56),
            title,
            font=title_f,
            fill=(*INK, 255),
        )

        portal = netctl.portal_url().rstrip("/") + "/wlan"
        lines = [
            "Home network unreachable",
            "or credentials invalid.",
            "",
            "On your phone / tablet:",
            f'1. Join WiFi "{netctl.AP_SSID}"',
            "   (no password)",
            "2. Captive portal often opens itself,",
            "   otherwise open in browser:",
            f"   {portal}",
            "3. Enter home WiFi name + password",
            "   → Save",
            "",
            'Then tap "Retry WiFi" here.',
        ]
        y = 130
        for line in lines:
            draw.text((48, y), line, font=body_f if line else small_f, fill=(*INK, 255))
            y += 34 if line else 14

        # Atem-Hinweis
        pulse = 0.35 + 0.15 * (0.5 + 0.5 * math.sin(now * 1.5))
        draw.text(
            (48, y + 20),
            f"AP active · {netctl.AP_SSID}",
            font=small_f,
            fill=(int(40 + 80 * pulse), int(90 + 40 * pulse), int(50 + 30 * pulse), 255),
        )
        return self._to_photo(frame)

    def _tick(self) -> None:
        if self._done:
            return
        now = time.perf_counter()
        with self.state.lock:
            show_ap = self.state.net.show_ap
            done_ok = self.state.net.done_ok
            bars_done = self.state.bars_done

        try:
            if show_ap:
                self._ensure_ap_panel()
            else:
                self._hide_ap_panel()
                try:
                    if not self._label.winfo_ismapped():
                        self._label.pack(fill=tk.BOTH, expand=True)
                except tk.TclError:
                    pass
                self._photo = self._compose_checks(now)
                self._label.configure(image=self._photo)
        except tk.TclError:
            return

        if done_ok and not show_ap:
            if self._ok_since is None:
                self._ok_since = now
            if (
                bars_done
                and (now - self._t0) >= MIN_BARS_S
                and (now - self._ok_since) >= HOLD_OK_S
            ):
                self._finish(EXIT_MENU)
                return

        self.root.after(33, self._tick)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    fullscreen = (
        "--fullscreen" in argv
        or os.environ.get("HUB_FULLSCREEN") == "1"
        or os.environ.get("HUB_CHILD_FULLSCREEN") == "1"
    )
    os.environ.setdefault("XCURSOR_THEME", "traum-invisible")
    os.environ.setdefault("XCURSOR_SIZE", "32")
    root = tk.Tk()
    ui = SystemTestUI(root, fullscreen=fullscreen)
    root.mainloop()
    return int(getattr(ui, "exit_code", EXIT_MENU))


if __name__ == "__main__":
    raise SystemExit(main())
