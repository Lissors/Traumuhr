# Multimedia (MPD / myMPD / Spotify Connect)

Exklusiv-Modus vom Hub: SD-Musik, Webradio (Radio Browser / WebradioDB), Spotify nur als Connect-Lautsprecher.

## Pi-Setup

```bash
# vom PC:
python scripts/setup_multimedia_pi.py
```

Oder lokal auf dem Pi die Schritte im Script nachvollziehen.

| Komponente | Details |
|------------|---------|
| Musik | `assets/music/` + USB unter `assets/music/USB` → `/mnt/traumuhr-usb` (Automount) |
| MPD | `127.0.0.1:6600`, Config `multimedia/mpd.conf`, User-Unit `traumuhr-mpd` |
| LAN-Portal | `http://<pi-ip>/` (nginx :80) → Traumuhr / Multimedia; Mediacenter → **`:8081`** |
| myMPD | `http://<pi-ip>:8081/` (nicht unter `/media/` — sonst JS/API-Fehler) |
| Spotify | Raspotify Connect-Gerät **Traumuhr** (Avahi); bei Play: `mpc pause` |
| Handy-Ton | MPD HTTP-Stream `:8000` + myMPD lokale Wiedergabe (`/stream/`); Media Session für +/- |

Gateway einrichten: `python scripts/setup_gateway_pi.py`  
WLAN-Status nur im Hub-Hauptmenü — nicht im Player.

## Start / Ende

Hub → **Multimedia** → `session.py` (Chromium-Kiosk auf myMPD).  
Beim Start: gesamte Bibliothek in die Warteschlange, **Zufall + Repeat** (`shuffle_all.sh`).  
Zurück: Button **Zurück**, Escape oder **3× tippen** auf die blaue Leiste → Menü, `mpc stop`.

## Radio (Land & Genre-Filter)

1. **Radio** → **Favoriten** (keine WebradioDB-Suche, kein Home-Icon-Spam).  
2. Oben Filter-Tags wie **Country** / **Genres** tippen → Suche eingrenzen (Excel-ähnlich).  
3. **Einen** Sender tippen → nur der spielt (`replacePlay`), nicht das ganze Land.  
4. Setup: `python scripts/setup_radio_favorites_pi.py`  
5. Sync: `multimedia/sync_radios.py` (radio-browser.info → `/var/lib/mympd/webradios`).
