# Tech-Master – automatischer Instagram-Kanal für Kfz-Technik

Postet für **@woo.tech.master** vollautomatisch:

| Was | Wann (Wien) | Format |
|---|---|---|
| Positive Kfz-Technik-News | täglich ca. 12:07 | Karussell, 3 Slides 1080×1350 |
| „Bauteil der Woche“ Erklärvideo | sonntags ca. 18:03 | Reel 1080×1920, ~55 s, Sprecher + Untertitel |

GitHub Actions kann einige Minuten später starten.

## So funktioniert es

1. **News finden** (`config/feeds.json`): RSS-Feeds (electrive, Google-News-Suchen zu Batterie, Laden, Antrieb, Assistenz …).
   Positive Begriffe (Durchbruch, Weltpremiere, effizienter …) zählen mehr, negative (Rückruf, Unfall, Insolvenz …) schließen Meldungen aus.
   Schon gepostete Themen werden erkannt und übersprungen.
2. **Text schreiben** (`tech_master/writer.py`): Claude (Anthropic API, `claude-opus-5-5`) wählt die beste Meldung und schreibt Headline,
   3 Fakten, „Warum das zählt“, Caption und Hashtags. Sie darf **nur Fakten aus der Quelle** verwenden. Passt nichts, wird an diesem Tag nicht gepostet.
3. **Grafiken** (`tech_master/design.py`): eigenes Design, keine fremden Fotos/Logos. Schrift Inter (OFL-Lizenz, `assets/fonts`).
4. **Video** (`tech_master/video.py`): Skript → Sprachausgabe (Edge-TTS, Stimme de-AT-JonasNeural, kostenlos) → Frames mit Untertiteln → FFmpeg.
   Die ersten 6 Bauteile sind fertig geschrieben (`config/components.json`), danach schreibt die KI die Skripte.
5. **Veröffentlichen** (`tech_master/instagram.py`): Medien werden über GitHub Pages öffentlich bereitgestellt
   (Instagram lädt Bilder nur per URL), dann über die Instagram API mit Instagram-Login gepostet.
6. **Protokoll**: `output/<datum>/news.json` bzw. `reel.json` mit Status (`PUBLISHED`, `DRAFT`, `NO_CONTENT`, `PUBLISH_FAILED` …), Feed-Status und Link zum Post.

## Einrichtung (einmalig)

1. Instagram-Konto auf **Profi-Konto** (Creator oder Business) umstellen.
2. Repo **öffentlich** stellen (Settings → General → Danger Zone → Change visibility) und unter
   Settings → Pages bei „Source“ **GitHub Actions** wählen.
3. Meta-App auf developers.facebook.com anlegen → Anwendungsfall „Instagram API“ → „API-Einrichtung mit Instagram-Login“ →
   Konto hinzufügen → Token generieren.
4. Unter Settings → Secrets and variables → Actions anlegen:

| Secret | Pflicht | Inhalt |
|---|---|---|
| `INSTAGRAM_ACCESS_TOKEN` | ja | langlebiger Instagram-Token (60 Tage gültig) |
| `ANTHROPIC_API_KEY` | ja | Claude-API-Schlüssel (console.anthropic.com) für Texte und Skripte |
| `GH_PAT` | empfohlen | Fine-grained Token mit „Secrets: Read and write“ für dieses Repo – damit verlängert sich der Instagram-Token jeden Montag automatisch |
| `INSTAGRAM_USER_ID` | nein | wird sonst automatisch ermittelt |

5. Test: Actions → „Tech-Master täglicher News-Post“ → Run workflow (Häkchen „Nur Entwurf“ für einen Probelauf ohne Posten).

## Steuerung

- **Pausieren:** in `config/channel.json` `"publish": false` setzen (Inhalte werden weiter als Entwurf erstellt) oder Workflow in Actions deaktivieren.
- **Bauteil-Reihenfolge ändern:** `config/components.json` bearbeiten.
- **Quellen/Begriffe ändern:** `config/feeds.json`.
- **Farben, Handle, Stimme, Modell:** `config/channel.json`.

## Lokal testen

```bash
pip install -r requirements.txt   # Video braucht zusätzlich ffmpeg
python -m unittest discover -s tests -v
python -m tech_master.pipeline --mode daily --draft
python -m tech_master.pipeline --mode weekly --draft
```

## Content-Strategie

- **Positionierung:** „Kfz-Technik. Einfach erklärt.“ – positive Technik statt Skandal-News, verständlich für Autofans, korrekt für Profis.
- **Bio-Vorschlag:** `🔧 Kfz-Technik. Einfach erklärt. ⚡ Täglich positive Auto-Tech-News 🎬 Sonntags: Bauteil der Woche`
- **Formate:** Karussell (höchste Speicher-/Teilrate bei Wissensinhalten), Reel für Reichweite.
- **Interaktion:** Jede Caption endet mit einer Frage. Kommentare in der ersten Stunde selbst beantworten bringt zusätzliche Reichweite.
- **Hashtags:** 6–12 thematische deutsch/englische Tags plus `#kfztechnik #autotechnik #techmaster`.
