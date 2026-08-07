"""Layout and timing for Traumuhr on Pi (portrait 600×1024)."""
from __future__ import annotations

from pathlib import Path

# Panel (after kanshi transform 90)
SCREEN_W = 600
SCREEN_H = 1024

# Dial top, pendulum below (tuned: X −4 → centers at 296)
DIAL_X, DIAL_Y = -4, 0
DIAL_SIZE = 600
PEND_X, PEND_Y = -4, DIAL_SIZE
PEND_W, PEND_H = 600, SCREEN_H - DIAL_SIZE  # 424

# Video under hands (Ø600, centered on upper cutout)
VIDEO_SIZE = DIAL_SIZE
VID_DIR = Path(__file__).resolve().parent.parent / "assets" / "vid"
DEFAULT_VIDEO = VID_DIR / "dial.mp4"
if not DEFAULT_VIDEO.is_file():
    _cands = sorted(VID_DIR.glob("dial*.mp4"))
    DEFAULT_VIDEO = _cands[0] if _cands else VID_DIR / "dial1.mp4"

# Scale from ESP 480 dial → 600
S = DIAL_SIZE / 480.0

# Hands (ESP AA: thick 14/10, hub 10, shadow offset DY=8 DX=3)
HAND_HOUR_LEN = 0.28 * DIAL_SIZE
HAND_MIN_LEN = 0.40 * DIAL_SIZE
HAND_HOUR_BACK = 12.0 * S
HAND_MIN_BACK = 14.0 * S
HAND_HOUR_W = 14.0 * S
HAND_MIN_W = 10.0 * S
HAND_HUB_R = 10.0 * S
HAND_COLOR = (196, 196, 196)  # ~g_hand_color
SHADOW_COLOR = (24, 28, 24)  # COL_SHADOW 0x18E3
FACE_FALLBACK = (231, 220, 200)

# --- One shared lamp (upper-right). ---
LIGHT_X = 480.0
LIGHT_Y = 90.0
# Hands: short contact (ESP DX/DY style) — never projective tip-above
HAND_SHADOW_DIST = 8.0 * S
HUB_SHADOW_DIST = 7.0 * S
HAND_SHADOW_A = 0.22
# Pendulum bob cast: must clear the bob disc (~r80) or it vanishes underneath
# ESP: LIGHT+(P-L)*1.14 → ~50–60px peek; keep Y short enough to stay in opening
BOB_SHADOW_KX = 1.14
BOB_SHADOW_KY = 1.08
ROD_SHADOW_KX = 1.05  # less left than bob; was 1.12 (too far left)
ROD_SHADOW_KY = 1.12  # longer cast; was 1.06 (too short)
PEND_SHADOW_A = 0.40
PEND_SHADOW_R = 58.0 * S

# Pendulum (ESP 4s, bob Ø128 → ×S)
PEND_PERIOD_S = 4.0
PEND_AMP_RAD = 0.28
PEND_BOB_DIAM = int(round(128 * S))
PEND_BOB_R = PEND_BOB_DIAM * 0.5
PEND_ROD_W = 20.0 * S
PEND_ROD_COLOR = (41, 40, 40)  # COL_ROD-ish
PEND_BOB_COLOR = (196, 196, 196)  # match hand silver like ESP g_bob_color
PEND_BG = (231, 220, 200)  # cream like ESP COL_FACE

# Black passpartout: full screen, two circular openings (centers of each field)
PASSEPARTOUT = True
PASSEPARTOUT_TOP_D = 588  # dial field (tuned: −12 from 600)
PASSEPARTOUT_BOT_D = 350  # pendulum field
PASSEPARTOUT_TOP_C = (DIAL_X + DIAL_SIZE * 0.5, DIAL_Y + DIAL_SIZE * 0.5)  # (296, 300)
PASSEPARTOUT_BOT_C = (PEND_X + PEND_W * 0.5, PEND_Y + PEND_H * 0.5)  # (296, 812)

# Virtual hang point = upper circle center; bob rests at lower circle center
PEND_PIVOT = PASSEPARTOUT_TOP_C
PEND_REST = PASSEPARTOUT_BOT_C

TARGET_FPS = 30
WINDOW_TITLE = "Traumuhr"

# Soft transitions (seconds)
FADE_VIDEO_S = 3.0  # true video crossfade (old→new)
FADE_START_S = 3.0  # app boot: fade in from black
FADE_BRIGHT_S = 1.4  # kleines Nachziehen an die Zeitplan-Rampe
BRIGHT_RAMP_S = 10.0  # day/night + große Helligkeits-Sprünge (hoch/runter)
