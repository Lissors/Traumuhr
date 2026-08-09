# Traumuhr

**English** · [Deutsch](README.md) · Deep dive: [TRAUMUHR_DOKU_EN.md](TRAUMUHR_DOKU_EN.md)

Portrait kiosk for **Raspberry Pi 5**: alarm & ambient clock with a touch menu, Wi‑Fi setup, and multimedia.

```text
Power on → Menu → Traumuhr | Multimedia | Wi‑Fi | Power off
```

**License:** non-commercial — see [`LICENSE`](LICENSE).  
Personal use and exact unmodified copies: allowed. Commercialization: not allowed.

---

## What you need

| Part | Spec |
|------|--------|
| Computer | **Raspberry Pi 5** (**2 GB** is enough) |
| Display | **iPistBit** 7″ IPS HDMI touch, **1024×600**, included speakers (audio over HDMI). Amazon: [`B0D7HSXY37`](https://www.amazon.de/dp/B0D7HSXY37) |
| Power | Official Pi 5 USB‑C PSU |
| Storage | microSD (32 GB+), fresh Raspberry Pi OS |
| PC | Windows/Linux/macOS with Python 3 and SSH to the Pi |

There is **no** ready-made SD image in this repository. You install once using the steps below.

---

## What it does

1. **Menu** — light theme, blue buttons, portrait at the bottom  
2. **Traumuhr** — video dial, hands, pendulum, alarm, chime, tick, day/night  
3. **Multimedia** — local music, web radio, Spotify Connect (speaker)  
4. **Wi‑Fi** — save home network, or hotspot **Traumuhr** (`http://192.168.4.1`)

| Gesture on the clock | Effect |
|----------------------|--------|
| Double-tap | On-device settings |
| Triple-tap | Back to the menu |

Phone control: `http://<pi-address>/` (port 80) or `http://<pi-address>:8080/`.

---

## Installation (once, step by step)

Do these steps **in order**. Each step needs the previous one.

### 1. Set up Raspberry Pi OS

1. Flash **Raspberry Pi OS (64-bit, Desktop)** with the [Raspberry Pi Imager](https://www.raspberrypi.com/software/).  
2. In Imager settings set:
   - Username: `li`
   - Password: your password (remember it)
   - Hostname: `Traumuhr`
   - SSH: enabled
   - Wi‑Fi: your home network (or set it later via the hotspot)
3. Insert the card, connect the display (HDMI + USB touch), power on.  
4. Enable desktop autologin for user `li` (Raspberry menu → Preferences → Raspberry Pi Configuration → System).

Check: from your PC, `ping Traumuhr.local` (or find the IP). SSH must work:

```bash
ssh li@Traumuhr.local
```

### 2. Put the repo on the Pi

On the Pi (SSH or local terminal):

```bash
cd ~
sudo apt update
sudo apt install -y git python3-venv python3-pygame python3-numpy \
  python3-opencv python3-tk kanshi wlopm pipewire wireplumber
git clone https://github.com/Lissors/Traumuhr.git Traumuhr_Raspberry
cd Traumuhr_Raspberry/hub
python3 -m venv --system-site-packages .venv
```

### 3. Run setup scripts from your PC

Clone this repo on the PC (if you have not already), then in PowerShell / a terminal:

```powershell
cd path\to\Traumuhr_Raspberry

$env:TRAUMUHR_PI_HOST = "Traumuhr.local"
$env:TRAUMUHR_PI_USER = "li"
$env:TRAUMUHR_PI_PASS = "your-ssh-password"
```

Then run **in this order**:

```powershell
python scripts/deploy_pi.py
python scripts/fix_hdmi_audio_pi.py
```

Reboot the Pi (HDMI audio needs it):

```powershell
ssh li@Traumuhr.local "sudo reboot"
```

When the Pi is back:

```powershell
python scripts/setup_autostart_pi.py
python scripts/setup_gateway_pi.py
```

Set the autostart script (on the Pi):

```bash
cp ~/Traumuhr_Raspberry/hub/pi_kiosk.sh ~/run_traumuhr.sh
chmod +x ~/run_traumuhr.sh
```

Optional multimedia (music/Spotify):

```powershell
python scripts/setup_multimedia_pi.py
```

### 4. First boot check

1. Reboot the Pi.  
2. After boot: light **menu** (white, blue buttons).  
3. Tap **Traumuhr** → portrait dial, touch works, sound from the panel speakers.  
4. In a browser: `http://Traumuhr.local/` or `http://Traumuhr.local:8080/`  
5. On the clock, **triple-tap** → back to the menu.

No sound: run `fix_hdmi_audio_pi.py` again and reboot.

---

## Day to day: update code from the PC

```powershell
$env:TRAUMUHR_PI_HOST = "Traumuhr.local"
$env:TRAUMUHR_PI_USER = "li"
$env:TRAUMUHR_PI_PASS = "your-ssh-password"
python scripts/deploy_pi.py
```

Custom dial video: create with [tools/videotool](tools/videotool/README_EN.md) or see `assets/vid/README.md`, then `python scripts/sync_vid_pi.py`.

---

## Try on a PC (no Pi)

```powershell
cd path\to\Traumuhr_Raspberry
python hub\menu.py
python -m traumuhr --windowed
python tools\videotool\videotool_pi.py
```

---

## Project layout

```text
Traumuhr_Raspberry/
├── hub/           Menu, intro, Wi‑Fi, autostart
├── traumuhr/      Clock + web UI
├── multimedia/    MPD / myMPD / Spotify
├── assets/        Videos, sounds, configs
├── scripts/       Setup & deploy PC → Pi
├── tools/         PC helpers (incl. dial video tool)
├── README.md
└── README_EN.md
```

---

## More detail

| Doc | Content |
|-----|---------|
| [TRAUMUHR_DOKU_EN.md](TRAUMUHR_DOKU_EN.md) | Architecture, ports, hearing curve, troubleshooting |
| [multimedia/README.md](multimedia/README.md) | Multimedia stack |
| [assets/vid/README.md](assets/vid/README.md) | Custom dial videos (600×600) |
| [tools/videotool/README_EN.md](tools/videotool/README_EN.md) | Crop / loop / export for the dial |

Printable case: [MakerWorld – iPistBit case](https://makerworld.com/de/models/3129009-case-for-ipistbit-7-ips-hdmi-touch-display) (Ingo_L).
