"""UI language DE/EN — persisted in state.json (default: de)."""
from __future__ import annotations

from . import state

LANGS = state.LANGS
DEFAULT_LANG = "de"

# key -> {de, en}
STRINGS: dict[str, dict[str, str]] = {
    # common
    "nav.home": {"de": "Hauptmenü", "en": "Main menu"},
    "nav.back": {"de": "Zurück", "en": "Back"},
    "nav.wlan": {"de": "WiFi", "en": "WiFi"},
    "action.save": {"de": "Speichern", "en": "Save"},
    "action.saving": {"de": "Speichere…", "en": "Saving…"},
    "action.ok": {"de": "✓ OK", "en": "✓ OK"},
    "action.error": {"de": "Fehler", "en": "Error"},
    "action.refresh": {"de": "Aktualisieren", "en": "Refresh"},
    "action.delete": {"de": "Löschen", "en": "Delete"},
    "status.active": {"de": "Aktiv", "en": "Active"},
    "status.inactive": {"de": "Inaktiv", "en": "Inactive"},
    "hint.setup_title": {
        "de": "Setup-Modus (kein Heim-WiFi)",
        "en": "Setup mode (no home WiFi)",
    },
    "label.active_from": {"de": "Aktiv von", "en": "Active from"},
    "label.active_to": {"de": "Aktiv bis", "en": "Active until"},
    "label.volume": {"de": "Lautstärke", "en": "Volume"},
    "label.advanced": {"de": "Erweiterte Einstellungen", "en": "Advanced settings"},
    "lang.toggle": {"de": "English", "en": "Deutsch"},
    "lang.label": {"de": "Sprache", "en": "Language"},
    # hub
    "hub.multimedia": {"de": "Music", "en": "Music"},
    "hub.shutdown": {"de": "Ausschalten", "en": "Shut down"},
    "hub.net.unknown": {"de": "Netz: unbekannt", "en": "Network: unknown"},
    "hub.net.ap": {"de": "AP: Traumuhr (Setup) · 192.168.4.1", "en": "AP: Traumuhr (Setup) · 192.168.4.1"},
    "hub.net.wifi": {"de": "WiFi", "en": "WiFi"},
    "hub.net.disconnected": {"de": "WiFi: getrennt", "en": "WiFi: disconnected"},
    "hub.net.not_connected": {"de": "WiFi: nicht verbunden", "en": "WiFi: not connected"},
    "hub.net.no_device": {"de": "WiFi: kein Gerät", "en": "WiFi: no device"},
    # index
    "index.title": {"de": "Traumuhr", "en": "Traumuhr"},
    "index.btn.traumuhr": {"de": "Traumuhr", "en": "Traumuhr"},
    "index.btn.multimedia": {"de": "Music", "en": "Music"},
    "index.btn.shutdown": {"de": "Ausschalten", "en": "Shut down"},
    "index.hint.setup_body": {
        "de": "Heimnetz nicht erreichbar oder Zugangsdaten falsch. Bitte unter WiFi SSID und Passwort eintragen, dann Speichern & Neustart.",
        "en": "Home network unreachable or wrong credentials. Enter SSID and password under WiFi, then Save & reboot.",
    },
    "index.shutdown.confirm": {
        "de": "Traumuhr jetzt ausschalten (shutdown -h)?",
        "en": "Shut down Traumuhr now (shutdown -h)?",
    },
    "index.shutdown.busy": {"de": "Fahre herunter…", "en": "Shutting down…"},
    # uhr
    "uhr.hint.setup_body": {
        "de": "Heimnetz nicht erreichbar — WiFi bitte im Hauptmenü → WiFi einrichten.",
        "en": "Home network unreachable — set up WiFi in Main menu → WiFi.",
    },
    "uhr.nav.zeit": {"de": "Zeit & Ntfy", "en": "Time & Ntfy"},
    "uhr.nav.live": {"de": "Live", "en": "Live"},
    "uhr.nav.video": {"de": "Zifferblatt-Video", "en": "Dial video"},
    "uhr.nav.sounds": {"de": "Sounds & Wecker", "en": "Sounds & alarm"},
    "uhr.nav.files": {"de": "Dateien", "en": "Files"},
    # video
    "video.title": {"de": "Zifferblatt-Video", "en": "Dial video"},
    "video.bright.title": {"de": "Display-Helligkeit", "en": "Display brightness"},
    "video.bright.day_pct": {"de": "Helligkeit aktiv %", "en": "Brightness active %"},
    "video.bright.night_pct": {
        "de": "Helligkeit dunkel % (0 = Panel echt aus)",
        "en": "Brightness dark % (0 = panel off)",
    },
    "video.mode.hand": {"de": "Hand", "en": "Manual"},
    "video.mode.zero": {"de": "0", "en": "0"},
    "video.mode.auto": {"de": "Automatik", "en": "Auto"},
    "video.hint.hand": {
        "de": "Video per Liste oder Wischen. Modus wechselt nur über Hand / 0 / Automatik.",
        "en": "Pick via list or swipe. Mode changes only via Manual / 0 / Auto.",
    },
    "video.hint.zero": {
        "de": "Startet mit Pur. Liste/Wischen ändern das Bild — Modus bleibt 0.",
        "en": "Starts with blank dial. List/swipe change the image — mode stays 0.",
    },
    "video.hint.auto": {
        "de": "Zufällig je Wechselzeit ab Mitternacht (1 Min = jede Minute). Liste/Wischen gelten für den aktuellen Slot.",
        "en": "Random per interval from midnight (1 min = every minute). List/swipe apply to the current slot.",
    },
    "video.auto_interval": {"de": "Wechselzeit (Minuten)", "en": "Change interval (minutes)"},
    "video.min_suffix": {"de": "Min", "en": "min"},
    "video.edit": {"de": "Edit", "en": "Edit"},
    "video.nick": {"de": "Nick", "en": "Nick"},
    "video.color.hand": {"de": "Zeiger", "en": "Hands"},
    "video.color.dial_bg": {"de": "Hintergrund Zeiger", "en": "Hands background"},
    "video.color.bob": {"de": "Pendelgewicht", "en": "Pendulum bob"},
    "video.color.rod": {"de": "Pendelstange", "en": "Pendulum rod"},
    "video.color.pend_bg": {"de": "Hintergrund Pendel", "en": "Pendulum background"},
    "video.numerals": {"de": "Ziffernblatt", "en": "Numerals"},
    "video.no_video": {"de": "ohne Video", "en": "no video"},
    "video.phase.day": {"de": "Hellphase", "en": "Day phase"},
    "video.phase.night": {"de": "Dunkelphase", "en": "Night phase"},
    "video.now.day": {"de": "Hell", "en": "Day"},
    "video.now.night": {"de": "Dunkel", "en": "Night"},
    "video.panel_off": {"de": "Panel aus", "en": "Panel off"},
    "video.active_prefix": {"de": "Aktiv:", "en": "Active:"},
    "video.interval_set": {"de": "Wechselzeit:", "en": "Interval:"},
    "video.mode_set": {"de": "Modus:", "en": "Mode:"},
    # sounds
    "sounds.title": {"de": "Sounds & Wecker", "en": "Sounds & alarm"},
    "sounds.alarm": {"de": "Wecker", "en": "Alarm"},
    "sounds.chime": {"de": "Stundenton", "en": "Hour chime"},
    "sounds.tick": {"de": "Pendelsound", "en": "Pendulum tick"},
    "sounds.tone": {"de": "Weckton", "en": "Alarm tone"},
    "sounds.test": {"de": "♫ Sound testen", "en": "♫ Test sound"},
    "sounds.chime.mode": {"de": "Modus", "en": "Mode"},
    "sounds.chime.simple": {"de": "Einfach (Ding)", "en": "Simple (ding)"},
    "sounds.chime.westminster": {"de": "Westminster", "en": "Westminster"},
    "sounds.speech.type": {"de": "Ansagetyp", "en": "Speech style"},
    "sounds.speech.east": {"de": "Ost (Viertel Zwei)", "en": "East (quarter two)"},
    "sounds.speech.west": {"de": "West (Viertel nach Eins)", "en": "West (quarter past one)"},
    "sounds.chime.schedule": {
        "de": "Zeiteinstellung Stundenton",
        "en": "Hour chime schedule",
    },
    "sounds.tick.schedule": {
        "de": "Zeiteinstellung Pendeltick",
        "en": "Pendulum tick schedule",
    },
    "sounds.night_vol": {
        "de": "Lautstärke nachts % (0 = aus)",
        "en": "Night volume % (0 = off)",
    },
    "sounds.tick.display_only": {
        "de": "Nur wenn Display/Panel an",
        "en": "Only when display/panel is on",
    },
    "sounds.random": {"de": "Zufall", "en": "Random"},
    "sounds.day.mo": {"de": "Mo", "en": "Mon"},
    "sounds.day.tu": {"de": "Di", "en": "Tue"},
    "sounds.day.we": {"de": "Mi", "en": "Wed"},
    "sounds.day.th": {"de": "Do", "en": "Thu"},
    "sounds.day.fr": {"de": "Fr", "en": "Fri"},
    "sounds.day.sa": {"de": "Sa", "en": "Sat"},
    "sounds.day.su": {"de": "So", "en": "Sun"},
    # zeit
    "zeit.title": {"de": "Zeit & Ntfy", "en": "Time & Ntfy"},
    "zeit.tz.title": {"de": "Zeitzone (Internet)", "en": "Timezone (internet)"},
    "zeit.tz.custom": {"de": "Benutzerdefiniert", "en": "Custom"},
    "zeit.tz.save": {"de": "Zeitzone speichern", "en": "Save timezone"},
    "zeit.manual.title": {
        "de": "Manuelle Zeit (AP oder Test)",
        "en": "Manual time (AP or test)",
    },
    "zeit.manual.send": {"de": "Zeit senden", "en": "Send time"},
    "zeit.ntfy.title": {"de": "Benachrichtigung (Ntfy)", "en": "Notifications (Ntfy)"},
    "zeit.ntfy.enable": {"de": "Aktivieren:", "en": "Enable:"},
    "zeit.ntfy.topic": {"de": "Thema", "en": "Topic"},
    "zeit.ntfy.prio": {"de": "Priorität", "en": "Priority"},
    "zeit.ntfy.save": {"de": "Ntfy speichern", "en": "Save Ntfy"},
    "zeit.ntfy.test": {"de": "Teste Ntfy", "en": "Test Ntfy"},
    "zeit.ph.posix": {"de": "POSIX String", "en": "POSIX string"},
    "zeit.ph.topic": {"de": "Dein Thema", "en": "Your topic"},
    # sd
    "sd.title": {"de": "Dateien", "en": "Files"},
    "sd.mkdir": {"de": "Ordner+", "en": "Folder+"},
    "sd.drop": {"de": "Dateien hierher ziehen oder", "en": "Drop files here or"},
    "sd.choose": {"de": "auswählen", "en": "choose"},
    "sd.col.name": {"de": "Name", "en": "Name"},
    "sd.col.size": {"de": "Größe", "en": "Size"},
    "sd.empty": {"de": "Leer.", "en": "Empty."},
    "sd.download": {"de": "Download", "en": "Download"},
    "sd.up": {"de": ".. (zurück)", "en": ".. (up)"},
    "sd.used": {"de": "belegt", "en": "used"},
    "sd.deleted": {"de": "Gelöscht.", "en": "Deleted."},
    "sd.mkdir_ok": {"de": "Ordner angelegt.", "en": "Folder created."},
    "sd.done": {"de": "Fertig.", "en": "Done."},
    "sd.uploading": {"de": "Lade hoch:", "en": "Uploading:"},
    "sd.confirm_delete": {"de": "Löschen?", "en": "Delete?"},
    # live
    "live.title": {"de": "Live", "en": "Live"},
    "live.prev": {"de": "Vorheriges Dial", "en": "Previous dial"},
    "live.next": {"de": "Nächstes Dial", "en": "Next dial"},
    "live.alt": {"de": "Aktuelles Bild der Traumuhr", "en": "Current Traumuhr image"},
    "live.audio_on": {"de": "Ton an", "en": "Sound on"},
    "live.audio_off": {"de": "Ton aus", "en": "Sound off"},
    "live.audio_hint": {
        "de": "Einmal tippen, damit Tick, Stundenton und Wecker am Handy hörbar sind.",
        "en": "Tap once so tick, hour chime, and alarm play on this phone.",
    },
    "live.audio_need_tap": {
        "de": "Ton bleibt an — einmal tippen, um den Handy-Ton freizuschalten.",
        "en": "Sound stays on — tap once to unlock phone audio.",
    },
    # wlan
    "wlan.title": {"de": "WiFi", "en": "WiFi"},
    "wlan.network": {"de": "Netzwerk", "en": "Network"},
    "wlan.scan": {"de": "Netzwerke suchen", "en": "Scan networks"},
    "wlan.ph.ssid": {"de": "Netzwerkname", "en": "Network name"},
    "wlan.ph.password": {"de": "Passwort", "en": "Password"},
    "wlan.save_reboot": {"de": "Speichern & Neustart", "en": "Save & reboot"},
    "wlan.ok_reboot": {"de": "✓ OK — Neustart…", "en": "✓ OK — rebooting…"},
    "wlan.hint.setup_body": {
        "de": "Heimnetz nicht erreichbar oder Zugangsdaten falsch. Unten SSID und Passwort eintragen, dann Speichern & Neustart.",
        "en": "Home network unreachable or wrong credentials. Enter SSID and password below, then Save & reboot.",
    },
    "wlan.footer.ap": {"de": "AP:", "en": "AP:"},
    "wlan.footer.wifi": {"de": "WiFi:", "en": "WiFi:"},
    "wlan.footer.status": {"de": "Status:", "en": "Status:"},
    "wlan.back_menu": {"de": "Zurück zum Menü…", "en": "Back to menu…"},
}


def normalize_lang(value: object) -> str:
    return state.normalize_lang(value)


def get_lang() -> str:
    return state.normalize_lang(state.load().get("lang", DEFAULT_LANG))


def set_lang(value: object) -> str:
    lang = state.normalize_lang(value)
    state.save({"lang": lang})
    return lang


def t(key: str, lang: str | None = None) -> str:
    lang = state.normalize_lang(lang or get_lang())
    entry = STRINGS.get(key) or {}
    return entry.get(lang) or entry.get(DEFAULT_LANG) or key


def catalog(lang: str | None = None) -> dict[str, str]:
    lang = state.normalize_lang(lang or get_lang())
    return {k: t(k, lang) for k in STRINGS}


def api_payload() -> dict:
    lang = get_lang()
    return {
        "lang": lang,
        "langs": list(LANGS),
        "strings": catalog(lang),
        "toggle_label": t("lang.toggle", lang),
    }
