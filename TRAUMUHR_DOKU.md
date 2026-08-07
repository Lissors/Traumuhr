# Traumuhr Raspberry Pi 5 — Projektbeschreibung

**Deutsch** · [English (TRAUMUHR_DOKU_EN.md)](TRAUMUHR_DOKU_EN.md) · Kurz: [README.md](README.md) / [EN](README_EN.md)

**Stand:** 2026-08-03  
**Zielgerät:** Raspberry Pi 5 · Pfad `/home/li/Traumuhr_Raspberry`  
**Maßgeblich daneben:** `README.md`

Dieses Dokument beschreibt das Traumuhr-System: Ziel (Wecker & Ambient-Uhr), Hardware, Software-Architektur, Module, Lautstärke/Hörkurve, Display, Netzwerk, Deploy, Konfiguration und bekannte Grenzen. Wo Specs nicht aus dem Repo hervorgehen, steht das explizit.

---

## 1. Projektziel und Überblick

Die Traumuhr ist eine **Wecker- und Ambient-Uhr** als Portrait-Kiosk (logisch **600×1024** Pixel) auf einem Raspberry Pi 5 mit 7″-HDMI-Touch-Display. Schwerpunkt: Weckzeiten, Stundenton, Tick, Tag/Nacht — plus Multimedia und WLAN. Apps hinter einem hellen Hauptmenü — **nie parallel**, immer exklusiv eine:

| App | Rolle |
|-----|--------|
| **Hub / Hauptmenü** | Startseite: Traumuhr · Multimedia · WLAN · Ausschalten |
| **Traumuhr (Uhr)** | Animiertes Zifferblatt (MP4), Zeiger, Pendel, Wecker, Stundenton, Tick, Helligkeit Tag/Nacht |
| **Multimedia** | MPD/myMPD-Kiosk: SD/USB-Musik, Webradio, Spotify Connect als Lautsprecher |

Historisch entstand die Traumuhr zuerst auf **ESP32-S3** (7″ Touch-LCD). Dieses Repo ist die **Pi-Hauptplattform** — Funktionsparität und Web-Steuerung orientieren sich am ESP-Vorbild (`alarm.json`, Captive-Portal, Gesten), laufen aber unter Linux/Wayland/pygame/nginx.

### Design- und Bedienprinzipien

- **Portrait-First:** Panel physisch 1024×600, softwareseitig um 90° gedreht (`kanshi` / `wlr-randr`).
- **Exklusiv-Apps:** Hub startet genau eine Child-App; Zurück per **3× Tippen** (Uhr, Multimedia).
- **Web + Display getrennt:** Viele HTML-Seiten laufen auch ohne Display-App; Audio-Tests brauchen die Uhr-App.
- **Handy steuert mit:** nginx-Portal auf :80; Hub-Launcher, WLAN, Sounds, SD.
- **Icons (Workspace-Regel):** Hub hell (weiß/schwarz, Buttons blau, Portrait unten).

### Architektur-Skizze

```text
┌──────────────────── Raspberry Pi 5 (labwc / Wayland) ────────────────────┐
│  hub/pi_kiosk.sh                                                         │
│    ├─ wifi_web.py          :8085   WLAN-Setup                             │
│    ├─ run_web.py           :8080   Traumuhr-API (always-on)               │
│    ├─ hub_launcher.py      :8083   Handy → App starten                    │
│    ├─ intro.py / systemtest.py     Boot-UI                                │
│    └─ menu.py              Tkinter Hub (Idle → Traumuhr nach ~60 s)       │
│         ├─ python -m traumuhr     pygame Display + optional Web           │
│         └─ multimedia/session.py  Chromium → myMPD :8081                  │
│                                                                          │
│  nginx :80       →  /var/www/traumuhr (HTML) + Proxy APIs                 │
│  nginx :8081     →  myMPD :8082 + /traum/* (Cover/IPC)                    │
│  PipeWire / wpctl · MPD :6600 · Samba \\Pi\Musik → /mnt/traumuhr-usb     │
└──────────────────────────────────────────────────────────────────────────┘
```

## 2. Hardware

### Bekannt / spezifiziert

| Komponente | Stand im Projekt | Quelle / Hinweis |
|------------|------------------|------------------|
| Rechner | **Raspberry Pi 5** | README, Deploy-Scripts |
| Display **Hersteller / Marke** | **iPistBit** | Amazon ASIN `B0D7HSXY37` |
| Display Typ | 7″ IPS HDMI-Touch, **1024×600**, Dual-Lautsprecher (mitgeliefert), treiberfrei | Produktseite / Betrieb |
| Native Panel-Mode | **1024×600** @ ~60 Hz | `pi_kiosk.sh`, kanshi, Custom-EDID |
| Logische Auflösung | **600×1024** Portrait (transform 90) | `config.py`, Hub, Apps |
| HDMI-Ausgang | `HDMI-A-1` (wlopm / wlr-randr) | `brightness.py`, Kiosk |
| Audio | Mitgelieferte Display-Lautsprecher — Ton **direkt über HDMI** (PipeWire/pygame, kein extra Amp) | `audio.py`, `fix_hdmi_audio_pi.py` |
| Touch | USB-HID kapazitiv (Wayland), unsichtbarer Cursor (`traum-invisible`) | Kiosk-Env |
| Netz | WLAN `wlan0` via NetworkManager; optional AP **Traumuhr** `192.168.4.1` | `netctl.py` |
| Speicher Musik | `assets/music/` + USB-Automount `/mnt/traumuhr-usb` → Symlink `assets/music/USB` | Multimedia/SD |

**Hinweis:** Frühere Doku nannte „Waveshare“ — das war eine Vermutung wegen gleicher Klasse (7″ / 1024×600 / HDMI+USB). Der **gekaufte Monitor ist iPistBit**, nicht Waveshare. Spezifikation und Software (Custom-EDID-Hersteller-ID `IPB`) passen zu iPistBit.

### Unbekannt / nicht festgeschrieben

- Exakte interne Panel-/Touch-Controller-Revision (Firmware-Label am Gerät).
- Kein zusätzlicher Verstärker nötig: die mitgelieferten Lautsprecher hängen am HDMI-Audio des Panels.
- Gehäuse-CAD: entfernt (nicht Teil des Projekts).
- Stromversorgung: für Pi 5 üblich offizielles USB-C-Netzteil (Empfehlung, nicht gemessen).

### Display-Geometrie (Software)

Aus `traumuhr/config.py`:

- Gesamtschirm: 600×1024
- Zifferblatt oben: 600×600 (Video + Zeiger)
- Pendelfeld unten: 600×424
- Passepartout: zwei Kreisöffnungen (oben Ø600, unten Ø350)
- Pendelperiode: **4,0 s**, Amplitude ~0,28 rad
- Ziel-FPS: 30
- Soft-Rampen: Video-Crossfade 3 s, Boot-Fade 3 s, große Helligkeitssprünge **10 s**, Feinnachzug 1,4 s

## 3. Software-Architektur

### Prozesslandschaft

| Prozess / Unit | Port | Lebensdauer | Aufgabe |
|---------------|------|-------------|---------|
| `hub/pi_kiosk.sh` → Intro/Systemtest/`menu.py` | — | Autostart | Portrait, Boot-UI, Child-Apps |
| `traumuhr/run_web.py` | **8080** | always-on | API, Uploads, Dateien ohne Display |
| `python -m traumuhr` | 8080 (shared) | nur im Uhr-Modus | pygame-Display, Audio, Preview |
| `hub/wifi_web.py` | **8085** | always-on | WLAN-Seite `/wlan` |
| `hub/hub_launcher.py` | **8083** | always-on | Handy: App wählen (`/hub-boot/`) |
| myMPD | **8082** intern | Multimedia | Webplayer-Backend |
| nginx mympd-kiosk | **8081** | Multimedia | öffentlich myMPD + `/traum/` |
| `traum-now-server` u. a. | **8099** | Multimedia | clear/stop/exit-IPC |
| MPD | **6600** | User-Unit `traumuhr-mpd` | Musikdaemon |
| nginx Gateway | **80** | System | Portal HTML + Proxy |

### Autostart-Kette

1. labwc/Wayland startet (User-Autologin).
2. systemd user `traumuhr.service` ruft `~/run_traumuhr.sh` auf — Inhalt synchron zu `hub/pi_kiosk.sh`.
3. Kiosk wartet auf Wayland-Socket, setzt Portrait (`kanshi` + `wlr-randr`), killt alte Child-Prozesse.
4. Startet bei Bedarf `wifi_web.py` und `run_web.py`.
5. Intro → Systemtest (RAM/SD/WLAN/NTP) → Hub-Menü mit `hub/.venv` oder System-Python.
6. Idle ~60 s ohne Auswahl → automatischer Start der Traumuhr (`IDLE_AUTO_TRAUMUHR_MS`).

### Statisches HTML vs. API

Früher proxyte nginx `/uhr` etc. auf :8080. Wenn nur das Menü lief, kam **502**. Lösung: HTML-Seiten liegen unter `/var/www/traumuhr` und werden **statisch** ausgeliefert; APIs und Uploads gehen weiter an :8080 (`traum-web` bzw. Display-App, die denselben Port wiederverwendet).

### IPC zwischen Web und Display

Weil `run_web` und die pygame-App **getrennte Prozesse** sind:

| Datei unter `assets/` | Zweck |
|----------------------|--------|
| `alarm.json` | Persistente Wecker-/Chime-/Tick-Einstellungen (mtime-aware Cache) |
| `alarm_cmd.txt` | Befehle vom Web an Display (`testAlarmStart`, `testStopAll`, …) |
| `alarm_vol.json` | Live-Lautstärke während Test (Slider → Display) |
| `alarm_test_status.json` | Display schreibt Busy → Web `/api/audioStatus` |
| `brightness.json` | Tag/Nacht-Helligkeit, `panel_power` |

## 4. Module im Detail

### 4.1 Hub (`hub/`)

- **`menu.py`:** helles Tkinter-Menü 600×1024, Buttons blau (`#1565c0`), Portrait `hub/assets/portrait.png`.
- Zeigt WLAN-Status via `nmcli` (SSID + IP oder AP-Hinweis).
- Startet Traumuhr / Multimedia als Child; killt Vorgänger sauber.
- **`intro.py` / `systemtest.py`:** Boot-UI vor dem Menü.
- **`pi_kiosk.sh`:** Umgebung (`SDL_VIDEODRIVER=wayland`, Cursor, Pfade).
- **`hub_launcher.py`:** HTTP :8083 — Handy kann Apps starten (`traumuhr`, `multimedia`, `menu`).
- **`wifi_web.py`:** dedizierte WLAN-UI (inkl. Speichern → Cold-Restart).

### 4.2 Traumuhr Display (`traumuhr/app.py` + Grafik)

- pygame fullscreen Wayland (Fallback X11 möglich).
- **DialVideo:** MP4-Loop unter Zeigern; Themes/„pur“-Hintergründe.
- **Zeiger:** Stunden/Minuten mit Schatten (Lichtquelle oben rechts).
- **Pendel:** harmonische Schwingung, Schatten, Tick/Tock an Amplituden (wenn aktiv).
- **Gesten:** 2× Tippen → On-Device-Settings; 3× Tippen → Hub; Wisch links/rechts → Video wechseln.
- **Helligkeit:** Software-Overlay (Alpha) + bei 0 % optional Panel-Power via wlopm.
- **Preview:** Live-JPEG/MJPEG für Web `/live` und Handy.

### 4.3 Sounds / Alarm / Chime / Tick

| Feature | Keys in `alarm.json` | Dateien |
|---------|----------------------|---------|
| Wecker | `aa`, `times[7]`, `av`, `ak`, … | `assets/sounds/alarmsounds/` |
| Stundenton | `ca`, `cv`, Fenster `cf`–`ct`, Nacht `cn` | `assets/sounds/clock/` |
| Sekundentick | `ta`, `tv`, `tf`–`tt`, `tn`, `td` | `Tick.wav` / `Tock.wav` |

Defaults (Auszug): Wecker/Stundenton-Vol oft **10 %**, Tick **5 %**, Tick standardmäßig oft aus (`ta=0`). Nach Alarm: Helligkeits-Fade über ~60 s. Optional **ntfy**-Push (`assets/ntfy.json`).

Web-UI: `/sounds` — Tests laufen **nur auf dem Pi-Display** (kein Browser-HTML5-Play), gesteuert über Cmd-IPC.

### 4.4 Audio-Engine (`traumuhr/audio.py`)

- pygame.mixer über PipeWire/HDMI.
- Kurze Samples: Cache als **48 kHz Stereo-WAV** unter `assets/sounds/.cache48`.
- Prüft Default-Sink (`wpctl`): Dummy/Null → kein hörbarer Ton (Hinweis in `/api/audioInfo`).
- Sample-Scaling für sehr leise Gains (siehe Kapitel Hörkurve).
- Panel-Lautsprecher: Sink-Headroom oft **200 %** (`brightness.ensure_hdmi_audio`), analog Multimedia.

### 4.5 Fileserver / SD / USB (`fileserver.py`, `/sd`)

- Browser-Dateimanager über `assets/` (Videos, Sounds, Configs).
- Upload-Limit nginx **100m**.
- USB-Musik: Symlink `assets/music/USB`.
- Samba: `\\Traumuhr.local\Musik` → `/mnt/traumuhr-usb`, User `li`.

### 4.6 Multimedia (`multimedia/`)

- `session.py`: startet MPD-Stack, Chromium-Kiosk auf `http://127.0.0.1:8081`, Zurück-Chip / 3× Tippen → Hub + `mpc stop`.
- Quellen: lokale Bibliothek, Webradio, Spotify nur als **Connect**-Gerät „Traumuhr“ (Raspotify).
- Custom CSS/JS für Kiosk-UX und Cover.
- WLAN-Status bewusst **nur im Hub**, nicht im Player.

### 4.7 Web-Seiten (Traumuhr)

| URL | Seite |
|-----|--------|
| `/` | Portal / Index |
| `/uhr` | Uhr-Navigation |
| `/zeit` | Zeit/Zeitzone |
| `/video` | Videos, Themes, Helligkeit |
| `/sounds` | Alarm / Chime / Tick |
| `/sd` | Dateien |
| `/live` | Live-Vorschau |
| `/wlan` | WLAN (Hub-Service) |
| `/media` | Redirect → `:8081` |

## 5. Lautstärke und Hörkurve

Zentrale Funktion: `alarm_cfg.pct_to_gain()` — UI-Prozent (empfundene Lautheit) → lineare Amplitude 0…1.

1. Normiere Prozent `p` auf 0…1.
2. Bei `p == 0` → Gain 0; bei `p == 1` → Gain 1.
3. Sonst logarithmische Hörkurve über ca. **40 dB:** `g = 10 ** (-40 * (1 - p) / 20)`.
4. **Unter 2 %:** milder Extra-Fade (bei **1 %** Faktor **×0.15** auf dem Basisgewinn).

**Warum Sample-Scaling?** SDL_mixer kennt nur **128** Volume-Stufen. Gains unter ~1/128 werden stumm, wenn man nur Mixer-Volume setzt → PCM mit NumPy skalieren, danach `set_volume(1.0)`.

## 6. Display und Helligkeit

Datei: `assets/brightness.json` · Modul: `traumuhr/brightness.py`.

| Key | Default | Bedeutung |
|-----|---------|-----------|
| `day_from` / `day_to` | 07:00 / 22:00 | Tagesfenster |
| `day_pct` | 100 | Helligkeit Tag |
| `night_pct` | 0 | Helligkeit Nacht |
| `panel_power` | true | Bei 0 %: Panel wirklich aus |

- **Nicht DDC/CI / ddcutil** — bei diesem Panel riskant (Touch kann sterben).
- Stattdessen: **Software-Dim** (schwarzes Overlay mit Alpha).
- Bei **0 %** und `panel_power`: HDMI-Audio muten, dann **`wlopm --off HDMI-A-1`**.
- Compositor/kanshi kann Panel wieder einschalten → wlopm wird periodisch nachgedrückt (~3 s).
- Beim Wecker: `wake_for_alarm()` — Panel an, Dim aufheben.

**Nebenwirkung:** Panel-Aus zeigt kurz „No Signal“ und kann leicht knacken — Panel-Firmware, bewusst akzeptiert.

**HDMI-Audio:** Die mitgelieferten Dual-Lautsprecher am iPistBit bekommen den Ton **direkt über HDMI**. Viele Panels dieser Klasse melden kein brauchbares Audio-ELD → Custom-EDID `assets/edid/1024x600_audio.bin` via `scripts/fix_hdmi_audio_pi.py` (Hersteller-ID im EDID: `IPB` = iPistBit).

## 7. Netzwerk, URLs und Ports

| URL | Ziel |
|-----|------|
| `http://$TRAUMUHR_PI_HOST/` | nginx-Portal (HTTP) |
| `/uhr`, `/zeit`, `/live`, `/video`, `/sounds`, `/sd` | statisches HTML |
| `/api/*`, Uploads | Proxy → `127.0.0.1:8080` |
| `/wlan` | → :8085 |
| `/hub-boot/` | → :8083 Handy-Steuerung |
| `/media` | 302 → `http://<host>:8081/` |
| AP-Setup | SSID `Traumuhr`, Portal `http://192.168.4.1/` |
| Samba | `\\Traumuhr.local\Musik` |

```text
  80      nginx Traumuhr-Gateway
  8080    traum-web / Display-Web
  8081    nginx → myMPD
  8082    myMPD intern
  8083    hub_launcher
  8085    wifi_web
  8099    traum clear/stop/exit
  6600    MPD
  8000    MPD HTTP-Stream (Handy-Wiedergabe, wenn aktiv)
```

Portal nur HTTP :80.

## 8. Deploy und Betrieb

| | |
|---|---|
| SSH | `li@Traumuhr.local` (oder Host aus `TRAUMUHR_PI_HOST`) |
| Repo Pi | `/home/li/Traumuhr_Raspberry` |
| Arbeit PC | Sync/Deploy per Paramiko-Scripts unter `scripts/` |
| Env-Vars PC | `TRAUMUHR_PI_HOST`, `TRAUMUHR_PI_USER`, `TRAUMUHR_PI_PASS` |

| Gruppe | Beispiele | Zweck |
|--------|-----------|--------|
| Kern-Deploy | `deploy_pi.py`, `sync_vid_pi.py` | Code/Videos auf den Pi |
| Feature-Deploy | `deploy_*_pi.py` | gezielte Patches (nginx, Hub, Sounds, …) |
| Setup einmalig | `setup_autostart_pi.py`, `setup_gateway_pi.py`, `setup_multimedia_pi.py` | Grundsystem |
| Audio/Display-Fix | `fix_hdmi_audio_pi.py`, `fix_portrait_pi.py`, `fix_audio_*` | HDMI-EDID, Portrait, Audio |
| Verify/Probe | `_verify_*`, `_probe_*`, `_diag_*` | Diagnose nach Deploy |
| Restart | `restart_pi.py`, `_restart_*` | Dienste neu |

**Praxis:** PowerShell zerlegt Remote-One-Liner — lieber ein `deploy_*_pi.py` schreiben.

### Logs

- Hub: `/tmp/traum_hub.log`
- Multimedia: `/tmp/traum_multimedia.log`
- kanshi: `/tmp/kanshi.log`

## 9. Konfiguration und Pfade

| Datei | Inhalt |
|-------|--------|
| `alarm.json` | Wecker, Chime, Tick, Volumes, Zeitfenster |
| `brightness.json` | Tag/Nacht, panel_power |
| `wifi.json` | WLAN-Credentials (STA) — lokal, nicht committen |
| `ntfy.json` | Push — lokal, nicht committen |
| `vid/dial*.mp4` | Dial-Loops 600×600; öffentlich: Pur + Steamboat (`dial3.mp4`) |
| `sounds/...` | Alarm, Clock, Tick |
| `music/` (+ USB) | Multimedia-Bibliothek |
| `edid/1024x600_audio.bin` | Custom-EDID HDMI-Audio (iPistBit) |

| Pfad | Rolle |
|------|--------|
| `/home/li/run_traumuhr.sh` | Autostart-Kiosk (= `hub/pi_kiosk.sh`) |
| `/var/www/traumuhr/` | Statische Webseiten |
| `/etc/nginx/sites-available/traumuhr-gateway` | Portal nginx |
| `~/.config/kanshi/config` | Portrait-Output |
| `hub/.venv/` | Python für Hub / wifi_web / hub_launcher |
| `/mnt/traumuhr-usb` | USB-Musik |

### alarm.json — Schlüsselkurzreferenz

```text
aa  Alarm aktiv          av  Alarm-Vol %
times[7]  Mo…So HH:MM   ak  Alarm-Klang-Index
ca  Chime aktiv         cv  Chime-Vol %
cf/ct  Chime von/bis    cn  Chime nachts % (0=aus)
ta  Tick aktiv          tv  Tick-Vol %
tf/tt  Tick von/bis     tn  Tick nachts %
td  Tick nur wenn Panel an (1/0)
```

## 10. Bekannte Grenzen und Lessons Learned

1. **SDL 128 Volume-Steps** → Sample-Gain für leise Pegel.
2. **Kein DDC** für Helligkeit — Touch-Risiko; Overlay + wlopm.
3. **502 auf /uhr** → HTML static www + always-on traum-web.
4. **Doppel-Tick / Doppel-Prozesse** → nur eine Hub-/Display-Instanz.
5. **Web ≠ Display** → Alarm-Tests und Live-Vol brauchen Datei-IPC.
6. **HDMI Dummy-Sink** → Custom-EDID (`fix_hdmi_audio_pi.py`), sonst stumm.
7. **wlopm Off** → kurz No Signal / Knack möglich; Audio vorher muten.
8. **USB-Brightness-Tools** dieses Panels nicht ohne explizites OK.
9. **Runtime-/Hardware-Watchdog** nicht aktivieren (Reboot-Loops).
10. **PowerShell-Remote** fragil → Deploy-Scripts.
11. **client_max_body_size 100m** nötig für große Uploads.
12. **WLAN speichern** → Cold-Restart (ESP-ähnlich), nicht nur Soft-Reconnect.

## 11. Checkliste „läuft“

1. Boot → Intro → Systemtest → helles Menü mit Portrait und blauen Buttons.
2. Traumuhr: Dial + Pendel Portrait, Touch, Ton über HDMI (iPistBit-Lautsprecher).
3. Web `:80` Seiten + `:8080` APIs.
4. Sounds-Test vom Handy: Display spielt, Stop funktioniert (`testStopAll`).
5. Helligkeit Tag/Nacht; Nacht 0 % schaltet Panel (wlopm).
6. Multimedia :8081, Zurück zum Menü stoppt MPD.
7. Samba-Musik erreichbar (falls USB gemountet).

### Prompt-Snippet für neuen Chat

```text
Lies `README.md` und `TRAUMUHR_DOKU.md` im Repo-Root.
Pi: li@$env:TRAUMUHR_PI_HOST. Nur committen wenn ich es sage.
Kurze Antworten auf Deutsch.
Architektur: Hub exklusiv → Traumuhr / Multimedia;
Display: iPistBit 7″ 1024×600 HDMI-Touch;
traum-web :8080 always-on; nginx static HTML; Hörkurve 40 dB + 1%×0.15;
Helligkeit Overlay + wlopm, kein DDC.
```

### Verzeichnisüberblick

```text
Traumuhr_Raspberry/
├── hub/              Menü, Intro, Systemtest, Kiosk, WLAN-Web, Launcher
├── traumuhr/         Uhr (pygame) + Web-API + Pages
├── multimedia/       MPD/myMPD/Spotify-Kiosk
├── assets/           Videos, Sounds, JSON-Configs, Musik, EDID
├── scripts/          Deploy, Setup, Verify vom PC
├── TRAUMUHR_DOKU.md / TRAUMUHR_DOKU_EN.md
├── LICENSE           Non-commercial (see file)
└── README.md / README_EN.md
```

## 12. Grafikpipeline der Uhr

Ebenen von hinten nach vorne (pro Frame):

1. Video / Theme-Hintergrund im oberen 600×600-Feld.
2. Zeiger-Schatten, dann Zeiger und Nabe.
3. Pendelstange + Bob inkl. Schatten im unteren Feld.
4. Passepartout-Maske.
5. Helligkeits-Overlay.
6. Optional Alarm-Overlay, AP-Banner, Settings-UI.

Pendel: harmonische Schwingung, Periode 4,0 s. Tick/Tock an Amplitudenpunkten, sofern aktiv und Panel nicht aus (`td`). Video-Wechsel: Crossfade ca. **3 s**. Viele Maße vom ESP-Dial 480 px auf 600 px skaliert (`S = 600/480`).

## 13. Alarm-, Chime- und Tick-Abläufe

**Wecker:** Pro Wochentag eine Uhrzeit in `times[0…6]`. Bei Treffer: Display wecken, Overlay, Loop des Alarm-Samples (`ak`), Hörkurve aus `av`. Touch: Stop / Snooze. Optional ntfy.

**Stundenton:** Viertel/Stunden aus `assets/sounds/clock/`. Fenster `cf`–`ct` und Nachtvolumen `cn` entkoppelt von Display-Helligkeit.

**Sound-Test vom Handy:**

```text
Handy /sounds  →  traum-web :8080
              →  schreibt alarm_cmd.txt + alarm_vol.json
Display-App   →  take_cmds() / take_live_volume()
              →  spielt über audio.py
              →  publish_test_status(busy)
Stop          →  testStopAll
```

Ohne laufende Display-App: kein hörbarer Test — Architektur, kein Zufallsbug.

## 14. WLAN, Captive Portal und Fernsteuerung

`netctl.py` steuert NetworkManager: STA-Profil `Traumuhr-WiFi`, AP `Traumuhr-AP` mit `192.168.4.1`. Captive-Portal-Probes leitet nginx auf `/wlan`. Credentials in `assets/wifi.json`.

Nach „Speichern & Verbinden“: **Cold-Restart** (`traumuhr-cold-restart`), analog ESP.restart — Soft-Reconnect war zu langsam/unzuverlässig.

`hub_launcher` auf :8083 setzt die gewünschte App (Flag unter `/run/user/…/traum-launch-target`). Nach Rückkehr ins Menü: Menu-Hold (~25 s).

## 15. Multimedia-Stack

Beim Eintritt startet `session.py` User-Units (MPD), stellt nginx:8081 / myMPD:8082 sicher, öffnet Chromium im Profil `/tmp/traum-chromium-mm`. Spotify-Gerät heißt typisch **Traumuhr**. Zurück: Chip / Escape / 3× Tippen → `mpc stop`, Exit zum Hub.

## 16. Installation und Alltag

**Öffentliche Anleitung (Step-by-Step):** [`README.md`](README.md) — dort steht die komplette Frischinstallation.  
In diesem Repo gibt es **kein** fertiges SD-Image zum Flashen.

Kurz die Reihenfolge (Details nur im README):

1. RaspiOS 64-bit Desktop, User `li`, Autologin, SSH, Hostname `Traumuhr`.
2. Repo nach `/home/li/Traumuhr_Raspberry`, `hub/.venv` anlegen.
3. Vom PC: `deploy_pi.py` → `fix_hdmi_audio_pi.py` → Reboot → `setup_autostart_pi.py` → `setup_gateway_pi.py`.
4. `pi_kiosk.sh` nach `~/run_traumuhr.sh` kopieren.
5. Optional: `setup_multimedia_pi.py`.

### Alltag vom PC

```powershell
$env:TRAUMUHR_PI_HOST = "Traumuhr.local"
$env:TRAUMUHR_PI_USER = "li"
$env:TRAUMUHR_PI_PASS = "<passwort>"
python scripts/deploy_pi.py
python scripts/sync_vid_pi.py
```

## 17. Abhängigkeiten

| Bereich | Runtime |
|---------|---------|
| Traumuhr Display/Web | System-`python3` + pygame/numpy/opencv |
| Hub | `hub/.venv` (system-site-packages) oder `/usr/bin/python3` |
| Multimedia | MPD, myMPD, Chromium, Raspotify, nginx |
| Desktop | labwc/Wayland, kanshi, wlr-randr, wlopm, PipeWire |

## 18. Sicherheitshinweise (LAN-Gerät)

- Portal nur HTTP :80.
- Samba und SSH mit lokalem Passwort — nur im vertrauten LAN/VPN.
- WLAN-Passwörter und `ntfy.json` nicht committen.
- Portal/AP ist Setup-Hilfe, kein gehärtetes öffentliches Gateway.

## 19. Vergleich ESP-Traumuhr ↔ Pi-Traumuhr

| Aspekt | ESP (Referenz) | Pi 5 (dieses Repo) |
|--------|----------------|--------------------|
| Display | integriertes RGB-Touch oft 800×480-Klasse | **iPistBit** HDMI 1024×600 → Portrait 600×1024 |
| UI-Apps | Uhr-zentriert | Hub + Uhr + Multimedia |
| Web | ESP-HTTP | nginx + Python-HTTP |
| Config | `/alarm.json` Flash | `assets/alarm.json` |
| Dimmen | backlight / panel | Overlay + wlopm |
| Audio | I2S / Amp | HDMI (iPistBit-Speaker) + PipeWire + pygame |
| Status | Referenz / Altplattform | aktive Hauptplattform |

## 20. Glossar

| Begriff | Bedeutung |
|---------|-----------|
| Hub | Hauptmenü / Launcher |
| traum-web | always-on API auf :8080 |
| iPistBit | Hersteller/Marke des 7″ HDMI-Touch-Panels (Lautsprecher mitgeliefert, Ton direkt HDMI) |
| wlopm | Wayland-Output-Power-Management (Panel an/aus) |
| kanshi | Output-Profil (Portrait) |
| Hörkurve | `pct_to_gain`, ~40 dB log + Unter-2%-Fade |
| Sample-Gain | PCM skalieren wegen SDL 128 Steps |
| Passepartout | schwarze Maske mit zwei Kreisen |
| Dial | oberes Videofeld der Uhr |
| myMPD | Web-Frontend für MPD |
| Raspotify | Spotify Connect Daemon |
| ntfy | optionale Push-Benachrichtigung bei Alarm |

## 21. API-Kurzreferenz (Traumuhr :8080)

| Methode | Pfad | Zweck |
|---------|------|--------|
| GET | `/api/getAlarm` | alarm.json lesen |
| POST | `/api/setAlarm` | Alarm/Chime/Tick speichern |
| GET | `/api/alarmCmd?cmd=…` | Cmd-IPC (Tests, Stop) |
| GET | `/api/audioStatus` | Test busy? |
| GET | `/api/audioInfo` | Sink-Info / hörbar? |
| GET/POST | `/api/brightness` | Helligkeitsplan |
| GET | `/api/preview.jpg` | Live-Frame |
| GET | `/api/preview.mjpeg` | Live-Stream |
| GET | `/api/themes` | Theme-Liste |
| POST | `/api/video` | Dial-Video setzen |
| POST | `/api/theme` | Theme setzen |
| GET | `/api/sd/list` | Dateibaum |
| GET | `/api/sd/download` | Download |
| POST | `/api/sd/upload` | Upload |
| GET/POST | `/api/setTz`, `/api/setTime` | Zeit |
| GET/POST | `/api/getNtfy`, `/api/setNtfy`, `/api/testNtfy` | ntfy |
| POST | `/api/shutdown` | Herunterfahren |

Typische `alarmCmd`-Werte: `testAlarmStart`, `testChimeStart`, `testTickStart`, `testStopAll`.

## 22. Troubleshooting

### Kein Ton

- `wpctl status`: HDMI oder Dummy/Null?
- Custom-EDID installiert? (`fix_hdmi_audio_pi.py`, Reboot).
- Panel per wlopm aus? Volume / Nachtfenster `cn`/`tn` = 0?

### 502 oder leere Uhr-Seite

- Statische Files unter `/var/www/traumuhr`?
- Lauscht etwas auf :8080?

### Sound-Test bleibt „busy“

- Display-App muss laufen; `testStopAll`; nur eine Display-Instanz.

### Portrait falsch

- `kanshi` und `wlr-randr … --transform 90` erneut.

### Multimedia öffnet nicht

- Singleton-Locks unter `/tmp/traum-chromium-mm` löschen.
- myMPD 8082, nginx 8081 prüfen.

### Hub startet nicht

- `/tmp/traum_hub.log` lesen.
- Fehlt `hub/.venv`? Wayland-Socket noch nicht da?

## 23. Gesten und UX-Verträge

| Ort | Geste | Wirkung |
|-----|-------|---------|
| Hub | Tippen Button | App starten / Shutdown |
| Hub | Idle ~60 s | Auto-Start Traumuhr |
| Uhr | 2× Tippen | On-Device-Settings |
| Uhr | 3× Tippen | zurück Hub |
| Uhr | Wisch horizontal auf Dial | Video prev/next |
| Uhr | Alarm-Overlay | Stop / Snooze |
| Multimedia | Zurück-Chip / 3× Tippen / Esc | zurück Hub, mpc stop |

## 24. Dateibaum Sounds

```text
assets/sounds/
├── alarmsounds/     # Weckmelodien (Index ak) — lokal, oft nicht im öffentlichen Repo
├── clock/
│   ├── einfach/
│   ├── westminster/
│   └── <lang>/ …
├── tick/
│   ├── Tick.wav
│   └── Tock.wav
└── .cache48/        # generiert
```

## 25. Was bewusst nicht Teil dieses Dokuments ist

- Gehäuse-CAD (entfernt).
- Jede einzelne One-off-Datei `scripts/_*.py`.
- Spekulative BOM-Preise oder ungemessene Wattzahlen.

---

*Ende — Stand 2026-08-03. Inhalt aus Repo-Code, READMEs und Betriebspraxis.*
