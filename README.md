# Tech-Master News Automation — Starter v0.2

Automatisierte **Recherche und Entwurfserstellung** für @woo.tech.master.

## Was bereits funktioniert
- Feeds für Kfz-Technik/Elektromobilität einsammeln, Alter prüfen, Neuigkeiten priorisieren
- Sicherheits-, Rückruf-, Diagnose- und Werkstattthemen bevorzugen; fünf Alternativen in `themenauswahl.md` ausgeben
- Bereits berücksichtigte Meldungen über `data/state.json` nicht erneut auswählen
- Optional KI-Entwurf mit OpenAI API, sonst einfacher Recherche-Entwurf
- Eigene Instagram-Grafik (1080 × 1350) erzeugen – ausdrücklich als ENTWURF gekennzeichnet
- Jeden Tag um **07:30 Uhr (Europe/Vienna)** GitHub-Actions-Workflow
- Samstags um 07:45 Uhr Video-**Skriptkonzept** (noch kein fertiges Video)
- Ergebnisse werden im Repository unter `output/` gespeichert

## Sicherheit und redaktionelle Grenzen
- **Keine automatische Veröffentlichung**; selbst mit verbundenem Instagram/Metricool wird nichts gepostet.
- **Kein vollständiger Faktencheck**: RSS-Titel und Kurztexte reichen nicht aus. Fachliche Prüfung mit Originalartikel vor Veröffentlichung.
- Keine fremden Fotos, Logos oder Artikelkopien automatisiert übernommen.
- Keine Garantie, dass Feeds täglich passende Nachrichten liefern. Feeds können ausfallen.
- Keine harte Zusage zur punktgenauen Uhrzeit: GitHub Actions kann zeitversetzt starten.

## Einrichtung mit GitHub + Codex
1. Neues **privates** Repository `tech-master-news` auf GitHub erstellen, nicht in `knipsibox` arbeiten.
2. ZIP lokal entpacken. Auf GitHub im neuen Repository unter **Add file → Upload files** die **Inhalte** des entpackten Ordners hochladen (nicht die ZIP selbst). Wichtig: den versteckten Ordner `.github/` ebenfalls hochladen. Auf macOS zeigt `Cmd + Shift + .` versteckte Dateien an.
3. In Codex Cloud eine Umgebung mit dem Repository `tech-master-news` erstellen und veröffentlichen. Einstellungen: **Work in → Cloud → Select environment → Create environment**; neues Repository wählen, „Get started“, Einrichtung prüfen, „Publish“.
4. Optional: Unter **Repository → Settings → Secrets and variables → Actions → New repository secret** den Namen `OPENAI_API_KEY` anlegen. Der Standard ist `gpt-5.4-mini`. API-Nutzung wird getrennt vom ChatGPT-Abo berechnet; ohne Schlüssel entsteht ein Basisentwurf.
5. Unter Actions → „Tech-Master tägliche News-Entwürfe“ → „Run workflow“ den ersten Test ausführen.
6. Ergebnisse in `output/YYYY-MM-DD/` ansehen; **vor Veröffentlichung Originalquelle und technische Aussagen prüfen**.

### Lokal
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m tech_master.pipeline --mode daily
```

## Nächste Schritte für Codex
1. Nur Originalquellen/autorisierten Volltext für belegte technische Aussagen nutzen; pro Behauptung Quelle verlinken.
2. Manuelles Freigabe-Dashboard (`PENDING_REVIEW`, `APPROVED`, `REJECTED`) ergänzen.
3. Instagram-Bild als echte freigegebene finalisierte Karte exportieren, Quellenkette und Layout kontrollieren.
4. Metricool-Publisher optional an API koppeln. Metricool Advanced/Custom API-Tarif erforderlich, direkte Instagram Meta API ist Alternative.
5. Publisher: nur `APPROVED` und nie mehrfach publizieren, Audit-Log + Retry/Rate-Limits.
6. Wöchentlich echte 9:16 Videos mit eigenem Bildmaterial, Untertiteln, FFmpeg, TTS und Prüfung der Medienrechte erstellen.
7. Quellen-Zugänglichkeit überwachen und Ausfälle melden.

## Wichtige Detailinformation
Eine **Metricool-Verbindung innerhalb von ChatGPT** erlaubt nicht automatisch, dass ein GitHub-Workflow eigenständig über Metricool API posten darf. Dafür ist später eine separate zulässige API-Verbindung erforderlich.

## Codex-Auftrag nach dem Import

```text
Prüfe dieses Tech-Master-Starterprojekt. Führe pip install -r requirements.txt und
python -m unittest discover -s tests -v aus. Verbessere die RSS-Fehlerbehandlung,
Quellenbelege und Dublettenerkennung. Erzeuge einen PR statt direkt auf main zu pushen.
KEIN Auto-Posting aktivieren. Keine ungeprüften technischen Aussagen veröffentlichen.
```
