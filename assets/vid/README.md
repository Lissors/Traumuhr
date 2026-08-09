# Zifferblatt-Videos für die Traumuhr

## Was mitgeliefert wird

| Eintrag | Datei | Hinweis |
|--------|--------|---------|
| **Pur** | *(keine Datei)* | Eingebauter einfarbiger Hintergrund — immer da |
| **Steamboat** | `dial3.mp4` | Einziges mitgeliefertes Film-Beispiel (öffentlich gemeinfrei: *Steamboat Willie*, 1928) |

Alle anderen `dial*.mp4` sind **privat / lizenzpflichtig** und gehören **nicht** in ein öffentliches Paket oder ein Verkaufs-Image. Jeder kann eigene Loops selbst erzeugen und nach `assets/vid/` legen.

---

## Vorgaben (wichtig)

| | |
|---|---|
| Auflösung | **600 × 600** Pixel (quadratisch) |
| Abspielung | Endlos-**Loop** (Ende ≈ Anfang, möglichst unsichtbar) |
| Audio | **keine Tonspur** (Ton kommt von der Uhr: Tick, Gong, Wecker) |
| Format | MP4, H.264 (`yuv420p`) |
| Dateiname | `dial*.mp4` (z. B. `dial80.mp4`) — die App listet alle `dial*.mp4` |
| Anzeigename | optional in `themes.json` unter `nick` |

Das Video liegt unter den Zeigern im oberen Kreis. Zu große/andere Formate werden skaliert, sehen aber oft schlechter aus — besser von vornherein 600×600 schneiden.

---

## Schnittprogramm (kostenlos)

**Empfohlen (im Repo):** [tools/videotool](../../tools/videotool/README.md) — Ausschnitt, Loop-Suche, Naht, Export 600×600 ohne Ton.

English: [tools/videotool/README_EN.md](../../tools/videotool/README_EN.md).

```bash
python tools/videotool/videotool_pi.py
```

Alternativen für Einsteiger:

1. **[Shotcut](https://shotcut.org/)** (Windows/Mac/Linux) — schneiden, auf 600×600 bringen, exportieren  
2. Weitere: **OpenShot**, **DaVinci Resolve** (Free)

Grober Ablauf in Shotcut:

1. Clip öffnen  
2. Auf den gewünschten Loop-Ausschnitt schneiden (In/Out)  
3. Größe: Export / Filter so, dass **600×600** herauskommt (z. B. zentriert croppen)  
4. **Audio-Spur entfernen** oder stumm exportieren  
5. Als MP4 (H.264) speichern → nach `assets/vid/dialNN.mp4` kopieren  
6. Traumuhr neu starten oder Video in der Web-UI `/video` wählen  

**Loop-Tipp:** Anfang und Ende sollten farblich/motivisch ähnlich sein (gleicher Bildinhalt oder weicher Übergang). Sonst „springt“ der Loop.

---

## Optional: per ffmpeg (Kommandozeile)

Einmaliges Zuschneiden/Skalieren ohne Ton:

```bash
ffmpeg -i eingabe.mp4 -an ^
  -vf "scale=600:600:force_original_aspect_ratio=increase,crop=600:600" ^
  -c:v libx264 -pix_fmt yuv420p -movflags +faststart ^
  dial80.mp4
```

(Linux/macOS: `^` durch `\` ersetzen.)

---

## Themes / Anzeigename

Optional `assets/vid/themes.json` — pro Datei Farben und Spitzname. Beispiel nur für Mitliefer-Inhalt:

```json
{
  "updated": 0,
  "items": {
    "__pur__": { "nick": "Pur" },
    "dial3.mp4": { "nick": "Steamboat" }
  }
}
```

---

## Kurz für Paket / Image

- Mit: Code + **Pur** + **`dial3.mp4` (Steamboat)** + diese Anleitung  
- Ohne: übrige Videos, Wecktöne, Musik-DB, WLAN-/Alarm-Configs  
