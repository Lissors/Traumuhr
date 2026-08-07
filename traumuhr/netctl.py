"""WiFi STA / AP control via NetworkManager (ESP Traumuhr analogue)."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

from . import state

AP_SSID = "Traumuhr"
AP_CON = "Traumuhr-AP"
STA_CON = "Traumuhr-WiFi"  # single STA profile (avoids duplicate NM dialogs)
AP_ADDR = "192.168.4.1/24"
AP_IP = "192.168.4.1"
WIFI_IF = "wlan0"
CREDS_PATH = Path(__file__).resolve().parent.parent / "assets" / "wifi.json"
# backend may listen on 8080; public URL is always :80 via NAT redirect
PUBLIC_WEB_PORT = 80
BACKEND_WEB_PORT = int(os.environ.get("TRAUMUHR_WEB_PORT", "8080"))

_DNSMASQ_CAPTIVE = Path("/etc/NetworkManager/dnsmasq-shared.d/traumuhr-captive.conf")
_PORTAL_HELPER = Path("/usr/local/sbin/traumuhr-portal-nat")

_SUDO = ["sudo", "-n"]

_CAPTIVE_PATH_PREFIXES = (
    "/generate_204",
    "/gen_204",
    "/hotspot-detect",
    "/library/test",
    "/connecttest.txt",
    "/ncsi.txt",
    "/success.txt",
    "/canonical.html",
    "/redirect",
    "/fwlink",
    "/kindle-wifi",
    "/mobile/status.php",
)


def is_captive_probe(path: str) -> bool:
    pl = (path or "").lower()
    return any(pl == p or pl.startswith(p) for p in _CAPTIVE_PATH_PREFIXES)


def ensure_portal(backend_port: int | None = None) -> bool:
    """HTTP :80 → backend + AP DNS sinkhole (idempotent). Needs portal helper via deploy."""
    port = int(backend_port or BACKEND_WEB_PORT)
    if not _PORTAL_HELPER.is_file():
        return False
    r = _run(_SUDO + [str(_PORTAL_HELPER), str(port), AP_IP], timeout=20)
    return r.returncode == 0


def portal_url() -> str:
    return f"http://{AP_IP}/"


def schedule_restart(delay_s: float = 0.4) -> None:
    """ESP.restart() analogue: hard cold reboot (kein graceful Stop-Wait).

    Normales `reboot` wartet oft ~90s auf Service-Timeouts — deshalb der
    späte „Knack“. `-ff` / SysRq erzwingen sofortigen Coldstart.
    """
    import threading

    def _go() -> None:
        time.sleep(max(0.05, delay_s))
        # wifi.json muss auf Disk liegen bevor der Kernel sofort rebootet
        try:
            subprocess.run(["/bin/sync"], timeout=3, check=False)
        except Exception:
            pass
        # 1) Helper (SysRq)  2) reboot -ff  3) systemctl -ff
        for args in (
            _SUDO + ["/usr/local/sbin/traumuhr-cold-restart"],
            _SUDO + ["/usr/sbin/reboot", "-ff"],
            _SUDO + ["/sbin/reboot", "-ff"],
            _SUDO + ["/bin/systemctl", "reboot", "--force", "--force"],
        ):
            r = _run(args, timeout=5)
            if r.returncode == 0:
                break
        time.sleep(2)
        os._exit(0)

    threading.Thread(target=_go, daemon=True).start()


def schedule_shutdown(delay_s: float = 0.0) -> None:
    """Power off immediately: sudo shutdown -h now (halt)."""
    import threading

    def _go() -> None:
        if delay_s > 0:
            time.sleep(delay_s)
        r = _run(_SUDO + ["/usr/sbin/shutdown", "-h", "now"], timeout=15)
        if r.returncode != 0:
            r = _run(_SUDO + ["/sbin/shutdown", "-h", "now"], timeout=15)
        if r.returncode != 0:
            _run(_SUDO + ["/usr/sbin/poweroff"], timeout=15)
        os._exit(0)

    threading.Thread(target=_go, daemon=True).start()


def _run(args: list[str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        out = e.stdout if isinstance(e.stdout, str) else (e.stdout or b"").decode(
            "utf-8", "replace"
        )
        err = e.stderr if isinstance(e.stderr, str) else (e.stderr or b"").decode(
            "utf-8", "replace"
        )
        return subprocess.CompletedProcess(
            args,
            returncode=124,
            stdout=out or "",
            stderr=(err or "") + f"\nTIMEOUT after {timeout}s",
        )


def _nm(args: list[str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    r = _run(_SUDO + ["nmcli", *args], timeout=timeout)
    if r.returncode == 0:
        return r
    r2 = _run(["nmcli", *args], timeout=timeout)
    return r2 if r2.returncode == 0 else r


def load_creds() -> dict:
    try:
        data = json.loads(CREDS_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"ssid": "", "password": "", "prev_ssid": "", "prev_password": ""}


def save_creds(ssid: str, password: str) -> None:
    """Persist STA creds; keep previous pair for fallback if new SSID/AP fails."""
    ssid = (ssid or "").strip()
    password = password or ""
    old = load_creds()
    payload = {
        "ssid": ssid,
        "password": password,
        "prev_ssid": old.get("prev_ssid") or "",
        "prev_password": old.get("prev_password") or "",
    }
    old_ssid = (old.get("ssid") or "").strip()
    if old_ssid and old_ssid != ssid:
        payload["prev_ssid"] = old_ssid
        payload["prev_password"] = old.get("password") or ""
    CREDS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CREDS_PATH.with_suffix(".tmp")
    data = json.dumps(payload, indent=2) + "\n"
    with tmp.open("w", encoding="utf-8") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(CREDS_PATH)
    # Verzeichnisseintrag ebenfalls flushen (wichtig vor hard reboot)
    try:
        fd = os.open(str(CREDS_PATH.parent), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _try_prev_sta() -> bool:
    creds = load_creds()
    prev = (creds.get("prev_ssid") or "").strip()
    if not prev:
        return False
    return connect_sta(
        prev,
        creds.get("prev_password") or "",
        timeout_s=8,
        persist=True,
        allow_fallback=False,
    )


def sta_connected() -> bool:
    r = _nm(["-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"])
    for line in (r.stdout or "").splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[0] == WIFI_IF:
            return parts[1] == "connected" and parts[2] not in ("", AP_CON)
    return False


def ap_active() -> bool:
    r = _nm(["-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"])
    for line in (r.stdout or "").splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[0] == WIFI_IF:
            return parts[1] == "connected" and parts[2] == AP_CON
    return False


def sta_ssid() -> str:
    r2 = _nm(["-t", "-f", "ACTIVE,SSID", "dev", "wifi"])
    for line2 in (r2.stdout or "").splitlines():
        parts = line2.split(":")
        if len(parts) >= 2 and parts[0].lower() in ("yes", "ja", "sí", "oui") and parts[1]:
            return parts[1]
    r = _nm(["-t", "-f", "GENERAL.CONNECTION", "device", "show", WIFI_IF])
    for line in (r.stdout or "").splitlines():
        name = line.split(":", 1)[-1].strip()
        if name and name not in (AP_CON, "--", ""):
            return name
    return ""


def sta_ip() -> str:
    r = _nm(["-t", "-f", "IP4.ADDRESS", "device", "show", WIFI_IF])
    for line in (r.stdout or "").splitlines():
        # IP4.ADDRESS[1]:<pi-host>/24
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
        if m:
            ip = m.group(1)
            if ip != AP_IP:
                return ip
    return ""


def ntp_synced() -> bool:
    r = _run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"])
    return (r.stdout or "").strip().lower() == "yes"


def get_status() -> dict:
    creds = load_creds()
    ap = ap_active()
    sta = sta_connected()
    name = sta_ssid() if sta else (creds.get("ssid") or "--")
    if not name:
        name = "--"
    return {
        "ap_active": ap,
        "sta_active": sta,
        "sta_ip": sta_ip() if sta else "",
        "ap_ip": AP_IP if ap else "",
        "synced": ntp_synced(),
        "sd": True,
        "sta_name": name if name else "--",
        # configured SSID (wifi.json) — may differ from live link until reconnect
        "sta_ssid_cfg": (creds.get("ssid") or "").strip(),
        "sta_pass": (creds.get("password") or ""),
        "sta_pass_set": bool((creds.get("password") or "").strip()),
        "web_port": PUBLIC_WEB_PORT,
        "ap_portal": f"http://{AP_IP}/",
    }


def scan_wifi() -> list[dict]:
    # rescan can fail while AP is up; still try list
    _nm(["dev", "wifi", "rescan"], timeout=20)
    time.sleep(1.2)
    r = _nm(["-t", "-f", "SSID,SIGNAL", "dev", "wifi", "list"])
    out: list[dict] = []
    seen: set[str] = set()
    for line in (r.stdout or "").splitlines():
        if not line or ":" not in line:
            continue
        ssid, _, sig = line.partition(":")
        ssid = ssid.strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        try:
            rssi = int(sig.strip())
        except ValueError:
            rssi = 0
        # NM SIGNAL is 0..100; map roughly to dBm-ish for UI
        dbm = -100 + int(rssi * 0.6)
        out.append({"ssid": ssid, "rssi": dbm})
    out.sort(key=lambda x: x["rssi"], reverse=True)
    return out


def stop_ap() -> None:
    if ap_active():
        _nm(["connection", "down", AP_CON], timeout=20)


def ensure_ap_connection() -> None:
    r = _nm(["-t", "-f", "NAME", "connection", "show"])
    names = set((r.stdout or "").splitlines())
    if AP_CON not in names:
        _nm(
            [
                "connection",
                "add",
                "type",
                "wifi",
                "ifname",
                WIFI_IF,
                "con-name",
                AP_CON,
                "autoconnect",
                "no",
                "ssid",
                AP_SSID,
            ]
        )
    _nm(
        [
            "connection",
            "modify",
            AP_CON,
            "connection.interface-name",
            WIFI_IF,
            "connection.autoconnect",
            "no",
            "802-11-wireless.ssid",
            AP_SSID,
            "802-11-wireless.mode",
            "ap",
            "802-11-wireless.band",
            "bg",
            "802-11-wireless.channel",
            "6",
            "ipv4.method",
            "shared",
            "ipv4.addresses",
            AP_ADDR,
            "ipv6.method",
            "ignore",
        ]
    )
    # open AP like ESP (no password) — do not re-add security section
    _nm(["connection", "modify", AP_CON, "remove", "802-11-wireless-security"])


def start_ap() -> bool:
    """Bring up open AP SSID 'Traumuhr'. Returns True if beacon is up."""
    ensure_portal()
    _nm(["radio", "wifi", "on"], timeout=15)
    r = _nm(["-t", "-f", "NAME,DEVICE,TYPE", "connection", "show", "--active"])
    for line in (r.stdout or "").splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[1] == WIFI_IF:
            _nm(["connection", "down", parts[0]], timeout=15)
    _nm(["device", "disconnect", WIFI_IF], timeout=8)
    time.sleep(0.25)
    # recreate profile (avoids stale NM AP state)
    _nm(["connection", "delete", AP_CON], timeout=15)
    ensure_ap_connection()
    up = _nm(["connection", "up", AP_CON], timeout=12)
    if up.returncode == 0 and ap_active():
        return True
    time.sleep(0.4)
    up2 = _nm(["connection", "up", AP_CON], timeout=12)
    ok = up2.returncode == 0 and ap_active()
    if not ok:
        try:
            Path("/tmp/traumuhr_ap_fail.log").write_text(
                f"up1={up.returncode}\n{up.stdout}\n{up.stderr}\n"
                f"up2={up2.returncode}\n{up2.stdout}\n{up2.stderr}\n",
                encoding="utf-8",
            )
        except Exception:
            pass
    return ok


def _purge_other_wifi_profiles(keep: str) -> None:
    """Drop duplicate STA profiles so NM/Polkit does not re-prompt."""
    r = _nm(["-t", "-f", "NAME,TYPE", "connection", "show"])
    for line in (r.stdout or "").splitlines():
        parts = line.split(":")
        if len(parts) < 2:
            continue
        name, typ = parts[0], parts[1]
        if typ not in ("wifi", "802-11-wireless"):
            continue
        if name in (keep, AP_CON):
            continue
        _nm(["connection", "delete", name], timeout=15)


def _harden_sta_profile(con_name: str, ssid: str, password: str) -> None:
    """Store PSK in system connection (not agent/keyring); allow all users."""
    mods = [
        "connection",
        "modify",
        con_name,
        "connection.id",
        con_name,
        "connection.interface-name",
        WIFI_IF,
        "connection.autoconnect",
        "yes",
        "connection.permissions",
        "",
        "802-11-wireless.ssid",
        ssid,
        "802-11-wireless.mode",
        "infrastructure",
    ]
    _nm(mods)
    if password:
        _nm(
            [
                "connection",
                "modify",
                con_name,
                "802-11-wireless-security.key-mgmt",
                "wpa-psk",
                "802-11-wireless-security.psk",
                password,
                "802-11-wireless-security.psk-flags",
                "0",
            ]
        )
    else:
        _nm(["connection", "modify", con_name, "remove", "802-11-wireless-security"])


def ssid_visible(ssid: str, *, rescan: bool = True) -> bool:
    """True, wenn SSID in der aktuellen WLAN-Liste auftaucht."""
    ssid = (ssid or "").strip()
    if not ssid:
        return False
    if rescan:
        _nm(["dev", "wifi", "rescan"], timeout=8)
        time.sleep(0.8)
    r = _nm(["-t", "-f", "SSID", "dev", "wifi", "list"], timeout=10)
    want = ssid.casefold()
    for line in (r.stdout or "").splitlines():
        if (line or "").strip().casefold() == want:
            return True
    return False


def try_sta_soft(
    ssid: str,
    password: str,
    timeout_s: float = 8.0,
) -> bool:
    """Bekanntes STA prüfen/hochfahren — ohne Profil zu löschen und ohne AP-Fallback.

    Kurztimeout; Passwort wird nicht geloggt. Aufrufer verwirft die Variable danach.
    """
    ssid = (ssid or "").strip()
    if not ssid:
        return False
    if sta_connected():
        cur = (sta_ssid() or "").strip()
        if cur == ssid or not cur:
            return True
    # AP nur kurz weg, wenn wir wirklich STA versuchen
    if ap_active():
        stop_ap()
        time.sleep(0.3)
    up_timeout = max(5, min(12, int(timeout_s) + 2))
    r = _nm(["-t", "-f", "NAME", "connection", "show"])
    names = set((r.stdout or "").splitlines())
    if STA_CON in names:
        _harden_sta_profile(STA_CON, ssid, password or "")
        _nm(["connection", "up", STA_CON], timeout=up_timeout)
    else:
        add = [
            "connection",
            "add",
            "type",
            "wifi",
            "ifname",
            WIFI_IF,
            "con-name",
            STA_CON,
            "ssid",
            ssid,
        ]
        _nm(add)
        _harden_sta_profile(STA_CON, ssid, password or "")
        _nm(["connection", "up", STA_CON], timeout=up_timeout)

    deadline = time.time() + max(3.0, timeout_s)
    while time.time() < deadline:
        if sta_connected():
            cur = (sta_ssid() or "").strip()
            if not cur or cur == ssid:
                return True
        time.sleep(0.25)
    if sta_connected():
        cur = (sta_ssid() or "").strip()
        return (not cur) or cur == ssid
    return False


def connect_sta(
    ssid: str,
    password: str,
    timeout_s: float = 12.0,
    *,
    persist: bool = True,
    allow_fallback: bool = True,
) -> bool:
    ssid = (ssid or "").strip()
    if not ssid:
        return False
    if persist:
        save_creds(ssid, password or "")
    stop_ap()
    con_name = STA_CON
    # one profile only — remove duplicates / old Traumuhr-<ssid> / desktop copies
    _purge_other_wifi_profiles(con_name)
    _nm(["connection", "delete", con_name], timeout=15)

    add = [
        "connection",
        "add",
        "type",
        "wifi",
        "ifname",
        WIFI_IF,
        "con-name",
        con_name,
        "ssid",
        ssid,
    ]
    _nm(add)
    _harden_sta_profile(con_name, ssid, password or "")
    r = _nm(["connection", "up", con_name], timeout=int(timeout_s) + 5)
    if r.returncode != 0:
        # last resort: nmcli device wifi connect into our fixed name
        args = [
            "device",
            "wifi",
            "connect",
            ssid,
            "ifname",
            WIFI_IF,
            "name",
            con_name,
        ]
        if password:
            args.extend(["password", password])
        _nm(args, timeout=int(timeout_s) + 5)
        _harden_sta_profile(con_name, ssid, password or "")

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if sta_connected():
            _purge_other_wifi_profiles(con_name)
            return True
        time.sleep(0.5)
    if sta_connected():
        _purge_other_wifi_profiles(con_name)
        return True
    # ESP-style: bad STA → setup AP; if AP dead → last known good WiFi
    if start_ap():
        return False
    if allow_fallback and _try_prev_sta():
        return True
    return False


def _normalize_active_sta() -> None:
    """Prefer single Traumuhr-WiFi profile; remove desktop duplicates."""
    r = _nm(["-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"])
    active = ""
    for line in (r.stdout or "").splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[0] == WIFI_IF and parts[1] == "connected":
            active = parts[2]
            break
    if not active or active == AP_CON:
        return
    if active != STA_CON:
        # rename in place so link stays up
        _nm(["connection", "modify", active, "connection.id", STA_CON])
        active = STA_CON
    creds = load_creds()
    if creds.get("ssid"):
        _harden_sta_profile(active, creds["ssid"], creds.get("password") or "")
    _purge_other_wifi_profiles(STA_CON)


def ensure_network() -> str:
    """STA if possible, else AP. Returns 'sta' or 'ap'.

    ESP.restart() analogue: after app restart the radio may still be on the
    *old* network — if wifi.json SSID differs, force reconnect (or AP).
    If AP cannot come up, fall back to previous SSID so the Pi is not bricked.
    """
    ensure_portal()
    creds = load_creds()
    want = (creds.get("ssid") or "").strip()

    def _after_sta_fail() -> str:
        if start_ap() or ap_active():
            return "ap"
        if _try_prev_sta():
            return "sta"
        return "none"

    if sta_connected():
        current = (sta_ssid() or "").strip()
        if want and current and current != want:
            if connect_sta(
                want,
                creds.get("password") or "",
                timeout_s=8,
                persist=False,
                allow_fallback=False,
            ):
                return "sta"
            return _after_sta_fail()
        _normalize_active_sta()
        return "sta"

    # kurz auf NM nach Boot warten (nicht 5s+)
    for _ in range(4):
        time.sleep(0.25)
        if sta_connected():
            current = (sta_ssid() or "").strip()
            if want and current and current != want:
                if connect_sta(
                    want,
                    creds.get("password") or "",
                    timeout_s=8,
                    persist=False,
                    allow_fallback=False,
                ):
                    return "sta"
                return _after_sta_fail()
            _normalize_active_sta()
            return "sta"
    if want:
        # Erst schneller Soft-Versuch, dann kurzes connect_sta
        pw = creds.get("password") or ""
        if try_sta_soft(want, pw, timeout_s=6) or connect_sta(
            want,
            pw,
            timeout_s=8,
            persist=False,
            allow_fallback=False,
        ):
            return "sta"
        return _after_sta_fail()
    if start_ap() or ap_active():
        return "ap"
    if _try_prev_sta():
        return "sta"
    return "none"


def set_timezone_posix(tz: str) -> bool:
    """Store ESP-style POSIX TZ; map known presets to timedatectl IANA."""
    tz = (tz or "").strip()
    state.save({"tz": tz})
    mapping = {
        "CET-1CEST,M3.5.0,M10.5.0": "Europe/Berlin",
        "GMT0BST,M3.5.0/1,M10.5.0": "Europe/London",
        "MSK-3": "Europe/Moscow",
        "GST-4": "Asia/Dubai",
        "CST-8": "Asia/Shanghai",
        "JST-9": "Asia/Tokyo",
        "AEST-10AEDT,M10.1.0,M4.1.0/3": "Australia/Sydney",
        "<-03>3": "America/Sao_Paulo",
        "EST5EDT,M3.3.0,M11.1.0": "America/New_York",
        "PST8PDT,M3.2.0,M11.1.0": "America/Los_Angeles",
        "UTC0": "UTC",
    }
    iana = mapping.get(tz)
    if iana:
        r = _run(_SUDO + ["timedatectl", "set-timezone", iana])
        if r.returncode != 0:
            r = _run(["timedatectl", "set-timezone", iana])
        return r.returncode == 0
    os.environ["TZ"] = tz
    try:
        time.tzset()
    except Exception:
        pass
    return True


def set_manual_time(y: int, mo: int, d: int, h: int, m: int) -> bool:
    stamp = f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{m:02d}:00"
    _run(_SUDO + ["timedatectl", "set-ntp", "false"])
    r = _run(_SUDO + ["timedatectl", "set-time", stamp])
    if r.returncode != 0:
        r = _run(["timedatectl", "set-time", stamp])
    return r.returncode == 0


def main() -> int:
    import sys

    mode = ensure_network()
    st = get_status()
    print(json.dumps({"mode": mode, **st}, indent=2))
    return 0 if mode in ("sta", "ap") else 1


if __name__ == "__main__":
    raise SystemExit(main())
