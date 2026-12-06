# Tech Master News — Recherche, Medien und manuelle Freigabe

Für **@woo.tech.master**: täglich ein deutscher Beitrag zu Autos, E-Mobilität,
Verbrennungsmotoren und verwandter Technik; zusätzlich ein Reel pro Woche.

## Aktueller Stand (06.11.2026)

- Zwei aktive ChatGPT-Aufgaben bereiten täglich Beiträge und freitags ein Video vor.
- Vorhandene GitHub-Workflows sammeln weiterhin RSS-Rechercheentwürfe. Das sind
  zusätzliche Rechercheeingänge, keine finalen Beiträge und kein Publisher.
- `tech_master.render` erzeugt eigene 1080×1350-Karten und tatsächliche
  1080×1920-MP4s mit lesbaren Texten (H.264, AAC-Stille, 30 fps, ohne Fremdmaterial).
- `tech_master.review` bindet eine ausdrückliche Freigabe an den genauen Text und
  die Mediendateien; Änderungen machen die Freigabe ungültig.
- [Erste Freigabe mit Carousel und echtem 35-Sekunden-Reel](output/2026-11-06/freigabe/FREIGABE.md).
- Instagram ist im ChatGPT-Metricool-Connector verbunden. **Der Medienupload ist
  noch nicht verifiziert. Es gibt keinen unbeaufsichtigten Publisher.**
- Kein Beitrag wurde freigegeben, eingeplant oder veröffentlicht.

## Ablauf für die betreuende ChatGPT-Aufgabe

1. `config/editorial.json` lesen; RSS nur zur Themenfindung nutzen.
2. Originalartikel lesen, zentrale Aussagen nachprüfen, Quellen und Daten in
   `post.json` festhalten. Ungeprüfte RSS-Platzhalter nicht veröffentlichen.
3. Einen neuen datierten Beitragsordner anlegen; nicht ältere Beiträge überschreiben.
   Struktur wie `output/2026-11-06/freigabe/carousel/post.json` verwenden.
4. Medien erzeugen, prüfen und mit der vollständigen Caption und Quellen zeigen:
   „Darf ich diesen Beitrag so veröffentlichen?“ Keine Antwort bedeutet keine Freigabe.
5. Erst nach ausdrücklicher Zustimmung zu diesem Beitrag die Entscheidung notieren.
6. Unmittelbar vor Übergabe `assert_publishable` prüfen. **Dieses lokale Prüfmodul
   ersetzt keine technische Freigabesperre in Metricool.** Der Connector muss die
   Nutzerentscheidung respektieren; keine optionalen/automatischen Freigaben.
7. Medien über einen verfügbaren Upload nach Metricool übertragen. Lokale Pfade
   und private GitHub-Seiten sind keine abrufbaren Medien-URLs. Solange dieser
   Schritt fehlt, Blocker melden und nicht zur Veröffentlichung einplanen.
8. Erst mit verifiziertem Upload den freigegebenen Beitrag über den verbundenen
   Metricool-Connector übergeben. Erfolgreiches Ergebnis mit ID/UUID, Inhalt und
   Status unter `publication` im Beitrag speichern. Bei unbekanntem Ergebnis
   zuerst vorhandene Metricool-Posts abgleichen, niemals blind doppelt senden.
9. Geplant ist nicht veröffentlicht: erst den bestätigten Status entsprechend melden.

## Lokal ausführen

Python 3.11+, FFmpeg und DejaVu Sans müssen installiert sein.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m tech_master.render PFAD/post.json
.venv/bin/python -m tech_master.render PFAD/post.json --video
```

Nur nach tatsächlich erteilter Nutzerfreigabe:

```bash
.venv/bin/python -m tech_master.review PFAD/post.json approve --reviewer 'Kontoinhaber – ausdrückliche Chatfreigabe'
.venv/bin/python -m tech_master.review PFAD/post.json check
```

Diese Befehle veröffentlichen nichts. Nicht zu Testzwecken auf echten Beiträgen
freigeben; die Tests verwenden eigene temporäre Dateien.

## Noch offen bis zur vollständigen Veröffentlichungskette

Ein funktionierender Upload für erzeugte Medien in den Metricool-Connector muss
verifiziert werden. Ein Ende-zu-Ende-Publishingtest darf erst nach Freigabe eines
konkreten Beitrags stattfinden. Für einen GitHub-eigenen Publisher wären zusätzlich
separate API-Zugangsdaten nötig; die ChatGPT-Verbindung gewährt sie nicht.

## Bestehender RSS-Starter (Referenz)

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
