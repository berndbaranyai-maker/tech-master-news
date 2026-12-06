"""Texte mit Claude (Anthropic API) erzeugen: News-Post und Bauteil-Erklärskript (strukturierte JSON-Ausgabe)."""
from __future__ import annotations

import json
import os

from .design import CHANNEL

NEWS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["chosen_index", "reason", "category", "headline", "subline", "facts",
                 "why_it_matters", "caption", "hashtags"],
    "properties": {
        "chosen_index": {"type": "integer", "description": "Index der gewählten Meldung, -1 wenn keine passt"},
        "reason": {"type": "string"},
        "category": {"type": "string", "description": "1-2 Wörter, z. B. Batterie, Laden, Antrieb, Assistenz"},
        "headline": {"type": "string", "description": "max. 70 Zeichen, deutsch, konkret, kein Clickbait"},
        "subline": {"type": "string", "description": "max. 140 Zeichen"},
        "facts": {"type": "array", "items": {"type": "string"}, "description": "genau 3 Fakten, je max. 110 Zeichen"},
        "why_it_matters": {"type": "string", "description": "max. 320 Zeichen: Nutzen für Autofahrer/Technik"},
        "caption": {"type": "string", "description": "Instagram-Text ohne Hashtags, max. 1200 Zeichen"},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "6-10 Hashtags mit #"},
    },
}

SCRIPT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["component", "hook", "cover_text", "segments", "outro", "caption", "hashtags"],
    "properties": {
        "component": {"type": "string"},
        "hook": {"type": "string", "description": "Sprechtext Einstieg, max. 25 Wörter"},
        "cover_text": {"type": "string", "description": "max. 60 Zeichen"},
        "segments": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["heading", "voice", "bullets"],
                "properties": {
                    "heading": {"type": "string", "description": "max. 30 Zeichen"},
                    "voice": {"type": "string", "description": "Sprechtext, 25-40 Wörter"},
                    "bullets": {"type": "array", "items": {"type": "string"}, "description": "2-3 Stichpunkte, je max. 40 Zeichen"},
                },
            },
            "description": "genau 4 Abschnitte: Aufgabe, Funktionsweise, typische Defekte/Symptome, Tipp",
        },
        "outro": {"type": "string", "description": "Sprechtext Abschluss mit Aufruf zum Folgen, max. 20 Wörter"},
        "caption": {"type": "string", "description": "Instagram-Text ohne Hashtags, max. 900 Zeichen"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
}

NEWS_RULES = f"""Du bist Redakteur des Instagram-Kanals {CHANNEL['handle']} ({CHANNEL['tagline']}).
Der Kanal postet täglich EINE positive, technisch interessante Kfz-News auf Deutsch (Österreich/Deutschland).

Auswahl:
- Wähle aus den Kandidaten die Meldung mit dem klarsten technischen Fortschritt
  (neue Technik, Effizienz, Sicherheit, Laden, Batterie, Antrieb, Assistenz, Recycling, Werkstatttechnik).
- Keine Rückrufe, Unfälle, Brände, Pleiten, Stellenabbau, Politik, Börse, Werbung für Rabatte.
- Bevorzuge Meldungen mit konkreten technischen Angaben. Wenn keine geeignet ist: chosen_index = -1.

Schreiben:
- Verwende NUR Fakten aus Titel, Zusammenfassung und Artikeltext der gewählten Meldung.
  Keine Zahlen, Daten oder Modellnamen erfinden. Herstellerangaben als solche kennzeichnen ("laut Hersteller").
- Sachlich-positiv, verständlich für Autofans, fachlich korrekt für Kfz-Techniker. Kein Clickbait.
- Caption: 1 starke Einstiegszeile, 2-3 kurze Absätze, maximal 3 passende Emojis, am Ende eine Frage an die Community
  und die Zeile "Quelle: <Medium>". Keine Links (auf Instagram nicht klickbar). Keine Hashtags in der Caption.
- Hashtags: deutsch und englisch gemischt, thematisch passend.
"""

SCRIPT_RULES = f"""Du schreibst das Skript für ein ca. 50-60 Sekunden langes Erklär-Reel des Kanals {CHANNEL['handle']}
zum Thema "Bauteil der Woche". Sprache: Deutsch, Du-Ansprache, locker aber fachlich korrekt.
Nur gesichertes Lehrbuchwissen der Kfz-Technik, keine Herstellerspezifika, keine erfundenen Zahlen.
Bei Sicherheitsthemen (Bremsen, Hochvolt, Airbag) klar sagen, dass Arbeiten in die Fachwerkstatt gehören.
Gesamter Sprechtext (hook + segments + outro) 120-150 Wörter. Abschnitte genau: Aufgabe, Funktionsweise,
typische Defekte/Symptome, Tipp. Caption mit kurzer Zusammenfassung und Frage an die Community, ohne Hashtags.
"""


def ai_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _structured(instructions: str, payload: dict, name: str, schema: dict) -> dict:
    """Claude mit erzwungenem JSON-Schema aufrufen (structured outputs)."""
    import anthropic

    response = anthropic.Anthropic().beta.messages.create(
        model=os.getenv("CLAUDE_MODEL") or CHANNEL["claude_model"],
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=instructions,
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        output_config={"effort": CHANNEL.get("claude_effort", "medium"),
                       "format": {"type": "json_schema", "schema": schema}},
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Claude hat abgelehnt ({name})")
    if response.stop_reason == "max_tokens":
        raise RuntimeError(f"Antwort abgeschnitten ({name})")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def write_news_post(candidates: list[dict]) -> dict:
    payload = {"kandidaten": [
        {"index": i, "titel": a["title"], "medium": a["publisher"], "datum": a.get("published"),
         "zusammenfassung": a.get("summary", ""), "artikeltext": a.get("body", "")[:6000]}
        for i, a in enumerate(candidates)
    ]}
    return _structured(NEWS_RULES, payload, "news_post", NEWS_SCHEMA)


def write_component_script(component: str, notes: str = "") -> dict:
    payload = {"bauteil": component, "hinweise": notes}
    return _structured(SCRIPT_RULES, payload, "reel_script", SCRIPT_SCHEMA)


def clamp(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def build_caption(body: str, hashtags: list[str]) -> str:
    tags = []
    for tag in list(hashtags) + CHANNEL["base_hashtags"]:
        tag = "#" + tag.strip().lstrip("#").replace(" ", "")
        if len(tag) > 1 and tag.lower() not in {t.lower() for t in tags}:
            tags.append(tag)
    caption = f"{body.strip()}\n\n{' '.join(tags[:15])}"
    return caption[:2200]
