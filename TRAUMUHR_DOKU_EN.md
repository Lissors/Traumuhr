# Traumuhr Raspberry Pi 5 — Project documentation

**English** · [Deutsch (TRAUMUHR_DOKU.md)](TRAUMUHR_DOKU.md) · Short intro: [README_EN.md](README_EN.md)

**As of:** 2026-08-03  
**Target:** Raspberry Pi 5 · path `/home/li/Traumuhr_Raspberry`  
**Also primary:** `README.md` / `README_EN.md`

This document describes the Traumuhr system: goal (alarm & ambient clock), hardware, software architecture, modules, volume/hearing curve, display, network, deploy, configuration, and known limits. Where specs are not evident from the repo, that is stated explicitly.

---

## 1. Goal and overview

Traumuhr is an **alarm and ambient clock** as a portrait kiosk (logical **600×1024** pixels) on a Raspberry Pi 5 with a 7″ HDMI touch display. Focus: alarm times, hourly chime, tick, day/night — plus multimedia and Wi‑Fi. Apps behind a light main menu — **never in parallel**, always exactly one:

| App | Role |
|-----|--------|
| **Hub / main menu** | Home: Traumuhr · Multimedia · Wi‑Fi · Power off |
| **Traumuhr (clock)** | Animated dial (MP4), hands, pendulum, alarm, chime, tick, day/night brightness |
| **Multimedia** | MPD/myMPD kiosk: SD/USB music, web radio, Spotify Connect as speaker |

Historically Traumuhr started on **ESP32-S3** (7″ touch LCD). This repo is the **Pi main platform** — feature parity and web control follow the ESP model (`alarm.json`, captive portal, gestures) but run under Linux/Wayland/pygame/nginx.

### Design principles

- **Portrait-first:** Panel physically 1024×600, rotated 90° in software (`kanshi` / `wlr-randr`).
- **Exclusive apps:** Hub starts exactly one child; back via **triple-tap** (clock, multimedia).
- **Web ≠ display:** Many HTML pages work without the display app; audio tests need the clock app.
- **Phone control:** nginx portal on :80; Hub launcher, Wi‑Fi, sounds, SD.
- **Icons:** Hub light theme (white/black, blue buttons, portrait at bottom).

### Architecture sketch

```text
┌──────────────────── Raspberry Pi 5 (labwc / Wayland) ────────────────────┐
│  hub/pi_kiosk.sh                                                         │
│    ├─ wifi_web.py          :8085   Wi‑Fi setup                            │
│    ├─ run_web.py           :8080   Traumuhr API (always-on)               │
│    ├─ hub_launcher.py      :8083   Phone → start app                      │
│    ├─ intro.py / systemtest.py     Boot UI                                │
│    └─ menu.py              Tkinter Hub (idle → Traumuhr after ~60 s)      │
│         ├─ python -m traumuhr     pygame display + optional web           │
│         └─ multimedia/session.py  Chromium → myMPD :8081                  │
│                                                                          │
│  nginx :80       →  /var/www/traumuhr (HTML) + proxy APIs                 │
│  nginx :8081     →  myMPD :8082 + /traum/* (cover/IPC)                    │
│  PipeWire / wpctl · MPD :6600 · Samba \\Pi\Musik → /mnt/traumuhr-usb     │
└──────────────────────────────────────────────────────────────────────────┘
```

## 2. Hardware

### Known / specified

| Component | Project status | Source / note |
|------------|------------------|------------------|
| Computer | **Raspberry Pi 5** | README, deploy scripts |
| Display **manufacturer / brand** | **iPistBit** | Amazon ASIN `B0D7HSXY37` |
| Display type | 7″ IPS HDMI touch, **1024×600**, dual speakers (included), driver-free | Product page / operation |
| Native panel mode | **1024×600** @ ~60 Hz | `pi_kiosk.sh`, kanshi, custom EDID |
| Logical resolution | **600×1024** portrait (transform 90) | `config.py`, Hub, apps |
| HDMI output | `HDMI-A-1` (wlopm / wlr-randr) | `brightness.py`, kiosk |
| Audio | Included panel speakers — sound **directly over HDMI** (PipeWire/pygame, no extra amp) | `audio.py`, `fix_hdmi_audio_pi.py` |
| Touch | USB-HID capacitive (Wayland), invisible cursor (`traum-invisible`) | Kiosk env |
| Network | Wi‑Fi `wlan0` via NetworkManager; optional AP **Traumuhr** `192.168.4.1` | `netctl.py` |
| Music storage | `assets/music/` + USB automount `/mnt/traumuhr-usb` → symlink `assets/music/USB` | Multimedia/SD |

**Note:** Older docs guessed “Waveshare” because of the same class (7″ / 1024×600 / HDMI+USB). The **purchased monitor is iPistBit**, not Waveshare. Specs and software (custom EDID manufacturer ID `IPB`) match iPistBit.

### Unknown / not fixed

- Exact internal panel/touch controller revision (firmware label on the device).
- No extra amplifier needed: the included speakers are driven by the panel’s HDMI audio.
- Enclosure CAD: removed (not part of the project).
- Power supply: official USB-C PSU is usual for Pi 5 (recommendation, not measured).

### Display geometry (software)

From `traumuhr/config.py`:

- Full screen: 600×1024
- Dial top: 600×600 (video + hands)
- Pendulum field bottom: 600×424
- Passepartout: two circular openings (top Ø600, bottom Ø350)
- Pendulum period: **4.0 s**, amplitude ~0.28 rad
- Target FPS: 30
- Soft ramps: video crossfade 3 s, boot fade 3 s, large brightness jumps **10 s**, fine follow 1.4 s

## 3. Software architecture

### Process map

| Process / unit | Port | Lifetime | Role |
|---------------|------|-------------|---------|
| `hub/pi_kiosk.sh` → intro/systemtest/`menu.py` | — | Autostart | Portrait, boot UI, child apps |
| `traumuhr/run_web.py` | **8080** | always-on | API, uploads, files without display |
| `python -m traumuhr` | 8080 (shared) | clock mode only | pygame display, audio, preview |
| `hub/wifi_web.py` | **8085** | always-on | Wi‑Fi page `/wlan` |
| `hub/hub_launcher.py` | **8083** | always-on | Phone: choose app (`/hub-boot/`) |
| myMPD | **8082** internal | Multimedia | Web player backend |
| nginx mympd-kiosk | **8081** | Multimedia | public myMPD + `/traum/` |
| `traum-now-server` etc. | **8099** | Multimedia | clear/stop/exit IPC |
| MPD | **6600** | User unit `traumuhr-mpd` | Music daemon |
| nginx gateway | **80** | System | Portal HTML + proxy |

### Autostart chain

1. labwc/Wayland starts (user autologin).
2. systemd user `traumuhr.service` runs `~/run_traumuhr.sh` — synced with `hub/pi_kiosk.sh`.
3. Kiosk waits for Wayland socket, forces portrait (`kanshi` + `wlr-randr`), kills old children.
4. Starts `wifi_web.py` and `run_web.py` as needed.
5. Intro → system test (RAM/SD/Wi‑Fi/NTP) → Hub menu with `hub/.venv` or system Python.
6. Idle ~60 s with no selection → auto-start Traumuhr (`IDLE_AUTO_TRAUMUHR_MS`).

### Static HTML vs API

nginx used to proxy `/uhr` etc. to :8080. With only the menu running that caused **502**. Fix: HTML under `/var/www/traumuhr` is served **statically**; APIs and uploads still go to :8080 (`traum-web` or the display app reusing the same port).

### IPC between web and display

Because `run_web` and the pygame app are **separate processes**:

| File under `assets/` | Purpose |
|----------------------|--------|
| `alarm.json` | Persistent alarm/chime/tick settings (mtime-aware cache) |
| `alarm_cmd.txt` | Commands from web → display (`testAlarmStart`, `testStopAll`, …) |
| `alarm_vol.json` | Live volume during test (slider → display) |
| `alarm_test_status.json` | Display writes busy → web `/api/audioStatus` |
| `brightness.json` | Day/night brightness, `panel_power` |

## 4. Modules

### 4.1 Hub (`hub/`)

- **`menu.py`:** light Tkinter menu 600×1024, blue buttons (`#1565c0`), portrait `hub/assets/portrait.png`.
- Shows Wi‑Fi status via `nmcli` (SSID + IP or AP hint).
- Starts Traumuhr / Multimedia as child; cleanly kills predecessors.
- **`intro.py` / `systemtest.py`:** boot UI before the menu.
- **`pi_kiosk.sh`:** environment (`SDL_VIDEODRIVER=wayland`, cursor, paths).
- **`hub_launcher.py`:** HTTP :8083 — phone can start apps (`traumuhr`, `multimedia`, `menu`).
- **`wifi_web.py`:** dedicated Wi‑Fi UI (save → cold restart).

### 4.2 Traumuhr display (`traumuhr/app.py` + graphics)

- pygame fullscreen Wayland (X11 fallback possible).
- **DialVideo:** MP4 loop under hands; themes / “pur” backgrounds.
- **Hands:** hour/minute with shadows (light from upper right).
- **Pendulum:** harmonic motion, shadows, tick/tock at amplitudes (when enabled).
- **Gestures:** double-tap → on-device settings; triple-tap → Hub; swipe L/R → change video.
- **Brightness:** software overlay (alpha) + at 0% optional panel power via wlopm.
- **Preview:** live JPEG/MJPEG for web `/live` and phone.

### 4.3 Sounds / alarm / chime / tick

| Feature | Keys in `alarm.json` | Files |
|---------|----------------------|---------|
| Alarm | `aa`, `times[7]`, `av`, `ak`, … | `assets/sounds/alarmsounds/` |
| Hourly chime | `ca`, `cv`, window `cf`–`ct`, night `cn` | `assets/sounds/clock/` |
| Second tick | `ta`, `tv`, `tf`–`tt`, `tn`, `td` | `Tick.wav` / `Tock.wav` |

Defaults (excerpt): alarm/chime volume often **10%**, tick **5%**, tick often off by default (`ta=0`). After alarm: brightness fade ~60 s. Optional **ntfy** push (`assets/ntfy.json`).

Web UI `/sounds` — tests run **only on the Pi display** (no browser HTML5 playback), via cmd IPC.

### 4.4 Audio engine (`traumuhr/audio.py`)

- pygame.mixer over PipeWire/HDMI.
- Short samples: cache as **48 kHz stereo WAV** under `assets/sounds/.cache48`.
- Checks default sink (`wpctl`): Dummy/Null → no audible sound (hint in `/api/audioInfo`).
- Sample scaling for very quiet gains (see hearing-curve chapter).
- Panel speakers: sink headroom often **200%** (`brightness.ensure_hdmi_audio`), same as multimedia.

### 4.5 File server / SD / USB (`fileserver.py`, `/sd`)

- Browser file manager over `assets/` (videos, sounds, configs).
- nginx upload limit **100m**.
- USB music: symlink `assets/music/USB`.
- Samba: `\\Traumuhr.local\Musik` → `/mnt/traumuhr-usb`, user `li`.

### 4.6 Multimedia (`multimedia/`)

- `session.py`: starts MPD stack, Chromium kiosk on `http://127.0.0.1:8081`, back chip / triple-tap → Hub + `mpc stop`.
- Sources: local library, web radio, Spotify only as **Connect** device “Traumuhr” (Raspotify).
- Custom CSS/JS for kiosk UX and covers.
- Wi‑Fi status intentionally **only in the Hub**, not in the player.

### 4.7 Web pages (Traumuhr)

| URL | Page |
|-----|--------|
| `/` | Portal / index |
| `/uhr` | Clock navigation |
| `/zeit` | Time / timezone |
| `/video` | Videos, themes, brightness |
| `/sounds` | Alarm / chime / tick |
| `/sd` | Files |
| `/live` | Live preview |
| `/wlan` | Wi‑Fi (Hub service) |
| `/media` | Redirect → `:8081` |

## 5. Volume and hearing curve

Central function: `alarm_cfg.pct_to_gain()` — UI percent (perceived loudness) → linear amplitude 0…1.

1. Normalize percent `p` to 0…1.
2. If `p == 0` → gain 0; if `p == 1` → gain 1.
3. Else log hearing curve over ~**40 dB:** `g = 10 ** (-40 * (1 - p) / 20)`.
4. **Below 2%:** mild extra fade (at **1%** factor **×0.15** on the base gain).

**Why sample scaling?** SDL_mixer only has **128** volume steps. Gains below ~1/128 go silent if you only set mixer volume → scale PCM with NumPy, then `set_volume(1.0)`.

## 6. Display and brightness

File: `assets/brightness.json` · module: `traumuhr/brightness.py`.

| Key | Default | Meaning |
|-----|---------|-----------|
| `day_from` / `day_to` | 07:00 / 22:00 | Day window |
| `day_pct` | 100 | Day brightness |
| `night_pct` | 0 | Night brightness |
| `panel_power` | true | At 0%: really turn panel off |

- **Not DDC/CI / ddcutil** — risky on this panel (touch can die).
- Instead: **software dim** (black overlay with alpha).
- At **0%** and `panel_power`: mute HDMI audio, then **`wlopm --off HDMI-A-1`**.
- Compositor/kanshi may turn the panel back on → wlopm is reasserted periodically (~3 s).
- On alarm: `wake_for_alarm()` — panel on, dim cleared.

**Side effect:** Panel-off briefly shows “No Signal” and may crackle — panel firmware, accepted on purpose.

**HDMI audio:** The included dual speakers on the iPistBit get sound **directly over HDMI**. Many panels in this class report no useful audio ELD → custom EDID `assets/edid/1024x600_audio.bin` via `scripts/fix_hdmi_audio_pi.py` (EDID manufacturer ID: `IPB` = iPistBit).

## 7. Network, URLs, and ports

| URL | Target |
|-----|------|
| `http://$TRAUMUHR_PI_HOST/` | nginx portal (HTTP) |
| `/uhr`, `/zeit`, `/live`, `/video`, `/sounds`, `/sd` | static HTML |
| `/api/*`, uploads | Proxy → `127.0.0.1:8080` |
| `/wlan` | → :8085 |
| `/hub-boot/` | → :8083 phone control |
| `/media` | 302 → `http://<host>:8081/` |
| AP setup | SSID `Traumuhr`, portal `http://192.168.4.1/` |
| Samba | `\\Traumuhr.local\Musik` |

```text
  80      nginx Traumuhr gateway
  8080    traum-web / display web
  8081    nginx → myMPD
  8082    myMPD internal
  8083    hub_launcher
  8085    wifi_web
  8099    traum clear/stop/exit
  6600    MPD
  8000    MPD HTTP stream (phone playback, when enabled)
```

Portal HTTP :80 only.

## 8. Deploy and operations

| | |
|---|---|
| SSH | `li@Traumuhr.local` (or host from `TRAUMUHR_PI_HOST`) |
| Repo on Pi | `/home/li/Traumuhr_Raspberry` |
| Work on PC | Sync/deploy via Paramiko scripts under `scripts/` |
| PC env vars | `TRAUMUHR_PI_HOST`, `TRAUMUHR_PI_USER`, `TRAUMUHR_PI_PASS` |

| Group | Examples | Purpose |
|--------|-----------|--------|
| Core deploy | `deploy_pi.py`, `sync_vid_pi.py` | Code/videos to the Pi |
| Feature deploy | `deploy_*_pi.py` | Targeted patches (nginx, Hub, sounds, …) |
| One-time setup | `setup_autostart_pi.py`, `setup_gateway_pi.py`, `setup_multimedia_pi.py` | Base system |
| Audio/display fix | `fix_hdmi_audio_pi.py`, `fix_portrait_pi.py`, `fix_audio_*` | HDMI EDID, portrait, audio |
| Verify/probe | `_verify_*`, `_probe_*`, `_diag_*` | Post-deploy diagnostics |
| Restart | `restart_pi.py`, `_restart_*` | Restart services |

**Practice:** PowerShell mangles remote one-liners — prefer writing a `deploy_*_pi.py`.

### Logs

- Hub: `/tmp/traum_hub.log`
- Multimedia: `/tmp/traum_multimedia.log`
- kanshi: `/tmp/kanshi.log`

## 9. Configuration and paths

| File | Content |
|-------|--------|
| `alarm.json` | Alarm, chime, tick, volumes, time windows |
| `brightness.json` | Day/night, panel_power |
| `wifi.json` | Wi‑Fi credentials (STA) — local, do not commit |
| `ntfy.json` | Push — local, do not commit |
| `vid/dial*.mp4` | Dial loops 600×600; public: Pur + Steamboat (`dial3.mp4`) |
| `sounds/...` | Alarm, clock, tick |
| `music/` (+ USB) | Multimedia library |
| `edid/1024x600_audio.bin` | Custom EDID HDMI audio (iPistBit) |

| Path | Role |
|------|--------|
| `/home/li/run_traumuhr.sh` | Autostart kiosk (= `hub/pi_kiosk.sh`) |
| `/var/www/traumuhr/` | Static web pages |
| `/etc/nginx/sites-available/traumuhr-gateway` | Portal nginx |
| `~/.config/kanshi/config` | Portrait output |
| `hub/.venv/` | Python for Hub / wifi_web / hub_launcher |
| `/mnt/traumuhr-usb` | USB music |

### alarm.json — key quick reference

```text
aa  alarm active         av  alarm vol %
times[7]  Mon…Sun HH:MM  ak  alarm sound index
ca  chime active         cv  chime vol %
cf/ct  chime from/to     cn  chime night % (0=off)
ta  tick active          tv  tick vol %
tf/tt  tick from/to      tn  tick night %
td  tick only if panel on (1/0)
```

## 10. Known limits and lessons learned

1. **SDL 128 volume steps** → sample gain for quiet levels.
2. **No DDC** for brightness — touch risk; overlay + wlopm.
3. **502 on /uhr** → static HTML www + always-on traum-web.
4. **Double tick / double processes** → only one Hub/display instance.
5. **Web ≠ display** → alarm tests and live vol need file IPC.
6. **HDMI Dummy sink** → custom EDID (`fix_hdmi_audio_pi.py`), else silent.
7. **wlopm off** → brief No Signal / crackle possible; mute audio first.
8. **USB brightness tools** for this panel only with explicit OK.
9. **Do not enable** runtime/hardware watchdog (reboot loops).
10. **PowerShell remote** is fragile → deploy scripts.
11. **client_max_body_size 100m** needed for large uploads.
12. **Save Wi‑Fi** → cold restart (ESP-like), not soft reconnect only.

## 11. “It works” checklist

1. Boot → intro → system test → light menu with portrait and blue buttons.
2. Traumuhr: dial + pendulum portrait, touch, sound over HDMI (iPistBit speakers).
3. Web `:80` pages + `:8080` APIs.
4. Sound test from phone: display plays, stop works (`testStopAll`).
5. Day/night brightness; night 0% turns panel off (wlopm).
6. Multimedia :8081, back to menu stops MPD.
7. Samba music reachable (if USB mounted).

### Prompt snippet for a new chat

```text
Read README_EN.md and TRAUMUHR_DOKU_EN.md in the repo root
(or the German README.md / TRAUMUHR_DOKU.md).
Pi: li@$env:TRAUMUHR_PI_HOST. Commit only when I ask.
Architecture: Hub exclusive → Traumuhr / Multimedia;
Display: iPistBit 7″ 1024×600 HDMI touch (speakers included, audio over HDMI);
traum-web :8080 always-on; nginx static HTML; hearing curve 40 dB + 1%×0.15;
Brightness overlay + wlopm, no DDC.
```

### Directory overview

```text
Traumuhr_Raspberry/
├── hub/              Menu, intro, system test, kiosk, Wi‑Fi web, launcher
├── traumuhr/         Clock (pygame) + web API + pages
├── multimedia/       MPD/myMPD/Spotify kiosk
├── assets/           Videos, sounds, JSON configs, music, EDID
├── scripts/          Deploy, setup, verify from PC
├── TRAUMUHR_DOKU.md / TRAUMUHR_DOKU_EN.md
├── LICENSE           Non-commercial (see file)
└── README.md / README_EN.md
```

## 12. Clock graphics pipeline

Layers back to front (per frame):

1. Video / theme background in the upper 600×600 field.
2. Hand shadows, then hands and hub.
3. Pendulum rod + bob with shadow in the lower field.
4. Passepartout mask.
5. Brightness overlay.
6. Optional alarm overlay, AP banner, settings UI.

Pendulum: harmonic oscillation, period 4.0 s. Tick/tock at amplitude points if enabled and panel not off (`td`). Video change: crossfade ~**3 s**. Many sizes scaled from ESP dial 480 px to 600 px (`S = 600/480`).

## 13. Alarm, chime, and tick flows

**Alarm:** One time per weekday in `times[0…6]`. On hit: wake display, overlay, loop alarm sample (`ak`), hearing curve from `av`. Touch: Stop / Snooze. Optional ntfy.

**Hourly chime:** Quarters/hours from `assets/sounds/clock/`. Window `cf`–`ct` and night volume `cn` decoupled from display brightness.

**Sound test from phone:**

```text
Phone /sounds  →  traum-web :8080
               →  writes alarm_cmd.txt + alarm_vol.json
Display app    →  take_cmds() / take_live_volume()
               →  plays via audio.py
               →  publish_test_status(busy)
Stop           →  testStopAll
```

Without a running display app: no audible test — by design, not a random bug.

## 14. Wi‑Fi, captive portal, remote control

`netctl.py` drives NetworkManager: STA profile `Traumuhr-WiFi`, AP `Traumuhr-AP` at `192.168.4.1`. Captive-portal probes redirect nginx to `/wlan`. Credentials in `assets/wifi.json`.

After “Save & connect”: **cold restart** (`traumuhr-cold-restart`), like ESP.restart — soft reconnect was too slow/unreliable.

`hub_launcher` on :8083 sets the desired app (flag under `/run/user/…/traum-launch-target`). After return to menu: menu hold (~25 s).

## 15. Multimedia stack

On entry, `session.py` starts user units (MPD), ensures nginx:8081 / myMPD:8082, opens Chromium with profile `/tmp/traum-chromium-mm`. Spotify device is typically **Traumuhr**. Back: chip / Escape / triple-tap → `mpc stop`, exit to Hub.

## 16. Installation and day-to-day

**Public step-by-step guide:** [`README_EN.md`](README_EN.md) — full fresh install.  
This repository does **not** ship a ready-made SD image to flash.

Short order (details only in the README):

1. Raspberry Pi OS 64-bit Desktop, user `li`, autologin, SSH, hostname `Traumuhr`.
2. Repo to `/home/li/Traumuhr_Raspberry`, create `hub/.venv`.
3. From PC: `deploy_pi.py` → `fix_hdmi_audio_pi.py` → reboot → `setup_autostart_pi.py` → `setup_gateway_pi.py`.
4. Copy `pi_kiosk.sh` to `~/run_traumuhr.sh`.
5. Optional: `setup_multimedia_pi.py`.

### Day-to-day from PC

```powershell
$env:TRAUMUHR_PI_HOST = "Traumuhr.local"
$env:TRAUMUHR_PI_USER = "li"
$env:TRAUMUHR_PI_PASS = "<password>"
python scripts/deploy_pi.py
python scripts/sync_vid_pi.py
```

## 17. Dependencies

| Area | Runtime |
|---------|---------|
| Traumuhr display/web | System `python3` + pygame/numpy/opencv |
| Hub | `hub/.venv` (system-site-packages) or `/usr/bin/python3` |
| Multimedia | MPD, myMPD, Chromium, Raspotify, nginx |
| Desktop | labwc/Wayland, kanshi, wlr-randr, wlopm, PipeWire |

## 18. Security notes (LAN device)

- Portal HTTP :80 only.
- Samba and SSH with local password — trusted LAN/VPN only.
- Do not commit Wi‑Fi passwords or `ntfy.json`.
- Portal/AP is a setup aid, not a hardened public gateway.

## 19. ESP Traumuhr vs Pi Traumuhr

| Aspect | ESP (reference) | Pi 5 (this repo) |
|--------|----------------|--------------------|
| Display | integrated RGB touch often 800×480-class | **iPistBit** HDMI 1024×600 → portrait 600×1024 |
| UI apps | clock-centric | Hub + clock + multimedia |
| Web | ESP HTTP | nginx + Python HTTP |
| Config | `/alarm.json` flash | `assets/alarm.json` |
| Dimming | backlight / panel | Overlay + wlopm |
| Audio | I2S / amp | HDMI (iPistBit speakers) + PipeWire + pygame |
| Status | reference / legacy platform | active main platform |

## 20. Glossary

| Term | Meaning |
|---------|-----------|
| Hub | Main menu / launcher |
| traum-web | always-on API on :8080 |
| iPistBit | Brand of the 7″ HDMI touch panel (speakers included, audio over HDMI) |
| wlopm | Wayland output power management (panel on/off) |
| kanshi | Output profile (portrait) |
| Hearing curve | `pct_to_gain`, ~40 dB log + under-2% fade |
| Sample gain | PCM scale because of SDL 128 steps |
| Passepartout | Black mask with two circles |
| Dial | Upper video field of the clock |
| myMPD | Web frontend for MPD |
| Raspotify | Spotify Connect daemon |
| ntfy | Optional push notification on alarm |

## 21. API quick reference (Traumuhr :8080)

| Method | Path | Purpose |
|---------|------|--------|
| GET | `/api/getAlarm` | Read alarm.json |
| POST | `/api/setAlarm` | Save alarm/chime/tick |
| GET | `/api/alarmCmd?cmd=…` | Cmd IPC (tests, stop) |
| GET | `/api/audioStatus` | Test busy? |
| GET | `/api/audioInfo` | Sink info / audible? |
| GET/POST | `/api/brightness` | Brightness plan |
| GET | `/api/preview.jpg` | Live frame |
| GET | `/api/preview.mjpeg` | Live stream |
| GET | `/api/themes` | Theme list |
| POST | `/api/video` | Set dial video |
| POST | `/api/theme` | Set theme |
| GET | `/api/sd/list` | File tree |
| GET | `/api/sd/download` | Download |
| POST | `/api/sd/upload` | Upload |
| GET/POST | `/api/setTz`, `/api/setTime` | Time |
| GET/POST | `/api/getNtfy`, `/api/setNtfy`, `/api/testNtfy` | ntfy |
| POST | `/api/shutdown` | Shut down |

Typical `alarmCmd` values: `testAlarmStart`, `testChimeStart`, `testTickStart`, `testStopAll`.

## 22. Troubleshooting

### No sound

- `wpctl status`: HDMI or Dummy/Null?
- Custom EDID installed? (`fix_hdmi_audio_pi.py`, reboot).
- Panel off via wlopm? Volume / night window `cn`/`tn` = 0?

### 502 or empty clock page

- Static files under `/var/www/traumuhr`?
- Anything listening on :8080?

### Sound test stays “busy”

- Display app must run; `testStopAll`; only one display instance.

### Wrong orientation

- Re-run `kanshi` and `wlr-randr … --transform 90`.

### Multimedia won’t open

- Delete singleton locks under `/tmp/traum-chromium-mm`.
- Check myMPD 8082, nginx 8081.

### Hub won’t start

- Read `/tmp/traum_hub.log`.
- Missing `hub/.venv`? Wayland socket not ready yet?

## 23. Gestures and UX contracts

| Place | Gesture | Effect |
|-----|-------|---------|
| Hub | Tap button | Start app / shutdown |
| Hub | Idle ~60 s | Auto-start Traumuhr |
| Clock | Double-tap | On-device settings |
| Clock | Triple-tap | Back to Hub |
| Clock | Horizontal swipe on dial | Video prev/next |
| Clock | Alarm overlay | Stop / Snooze |
| Multimedia | Back chip / triple-tap / Esc | Back to Hub, mpc stop |

## 24. Sounds tree

```text
assets/sounds/
├── alarmsounds/     # Alarm tones (index ak) — local, often not in public repo
├── clock/
│   ├── einfach/
│   ├── westminster/
│   └── <lang>/ …
├── tick/
│   ├── Tick.wav
│   └── Tock.wav
└── .cache48/        # generated
```

## 25. Intentionally out of scope here

- Enclosure CAD (removed).
- Every one-off `scripts/_*.py`.
- Speculative BOM prices or unmeasured wattage.

---

*End — as of 2026-08-03. From repo code, READMEs, and operating practice.*
