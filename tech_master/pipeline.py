"""Täglich Kfz-Feeds lesen, einen geprüften Entwurf vorbereiten, lokal ablegen.

ACHTUNG: Kein Social-Media-Publishing. Beiträge bleiben bis zur Quellenprüfung
und bewusster Freigabe ENTWURF. RSS-Texte allein gelten NICHT als Faktencheck.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "data" / "state.json"
OUT = ROOT / "output"
CONFIG = ROOT / "config" / "feeds.json"
LOCAL_TIMEZONE = ZoneInfo("Europe/Vienna")

EDITORIAL_PRIORITY = {
    "rückruf": 10,
    "fahrstopp": 10,
    "brandgefahr": 9,
    "batteriebrand": 9,
    "softwarefehler": 8,
    "sicherheitsrisiko": 8,
    "airbag": 7,
    "brems": 7,
    "hauptuntersuchung": 7,
    "tüv": 7,
    "werkstatt": 6,
    "diagnose": 6,
    "reparatur": 5,
    "defekt": 5,
    "störanfällig": 5,
    "warnleuchte": 5,
}

EDITORIAL_PENALTIES = {
    "flotte": -4,
    "ladeangebot": -4,
    "förderprogramm": -3,
    "marktanteil": -3,
    "ladepark": -3,
    "schiff": -4,
    "bus": -2,
    "steuer": -2,
    "stellen": -2,
    "finanzierung": -2,
}

TITLE_STOPWORDS = {
    "als", "aus", "bei", "das", "der", "die", "ein", "eine", "einer", "erneut",
    "für", "gilt", "mehr", "mit", "nach", "noch", "und", "von", "was", "wegen",
}


def clean_text(value: str, limit: int = 1000) -> str:
    value = re.sub(r"<[^>]*>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()[:limit]


def strip_publisher_suffix(title: str, publisher: str) -> str:
    if not publisher:
        return title
    return re.sub(rf"\s+-\s+{re.escape(publisher)}$", "", title, flags=re.IGNORECASE).strip()


def stable_key(article: dict) -> str:
    # Identische URLs werden wiedererkannt; keine Textpassagen ungeprüft kopieren.
    basis = article.get("url") or article.get("title", "")
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def editorial_signals(article: dict) -> list[str]:
    title = article.get("title", "").casefold()
    return [term for term in EDITORIAL_PRIORITY if term in title]


def rank(article: dict, topics: list[str]) -> int:
    text = (article["title"] + " " + article["summary"]).casefold()
    title = article["title"].casefold()
    topic_score = sum(1 for term in topics if term.casefold() in text)
    priority_score = sum(weight for term, weight in EDITORIAL_PRIORITY.items() if term in title)
    penalty_score = sum(weight for term, weight in EDITORIAL_PENALTIES.items() if term in title)
    return topic_score + priority_score + penalty_score + (2 if article.get("published") else 0)


def story_key(article: dict) -> str:
    """Gleiche Meldungen aus Direktfeed und Google News zusammenführen."""
    title = strip_publisher_suffix(article.get("title", ""), article.get("publisher", ""))
    normalized = re.sub(r"[^a-z0-9äöüß]+", " ", title.casefold()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def story_tokens(article: dict) -> set[str]:
    title = strip_publisher_suffix(article.get("title", ""), article.get("publisher", ""))
    tokens = re.findall(r"[a-z0-9äöüß]+", title.casefold())
    normalized = {token[:-1] if token.endswith("s") and len(token) > 5 else token for token in tokens}
    return {token for token in normalized if len(token) > 2 and token not in TITLE_STOPWORDS}


def stories_similar(left: dict, right: dict) -> bool:
    if story_key(left) == story_key(right):
        return True
    left_tokens, right_tokens = story_tokens(left), story_tokens(right)
    shared = left_tokens & right_tokens
    union = left_tokens | right_tokens
    return len(shared) >= 3 and bool(union) and len(shared) / len(union) >= 0.4


def select_shortlist(articles: list[dict], limit: int = 5) -> list[dict]:
    """Neben dem Sieger möglichst verschiedene redaktionelle Blickwinkel zeigen."""
    selected = []
    themes = set()
    for article in articles:
        signals = editorial_signals(article)
        theme = next((signal for signal in signals if signal != "rückruf"), "allgemein")
        if not selected or theme not in themes:
            selected.append(article)
            themes.add(theme)
        if len(selected) == limit:
            return selected
    for article in articles:
        if article not in selected:
            selected.append(article)
        if len(selected) == limit:
            break
    return selected


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"seen": [], "latest": None}


def read_feeds(config: dict) -> list[dict]:
    from calendar import timegm
    import feedparser

    now = datetime.now(timezone.utc).timestamp()
    articles = []
    for url in config["rss"]:
        try:
            parsed = feedparser.parse(
                url,
                agent=config.get("user_agent", "TechMasterNews/0.2 (independent draft research)"),
            )
            status = getattr(parsed, "status", None)
            if isinstance(status, int) and status >= 400:
                print(f"WARNUNG: RSS-Feed antwortet mit HTTP {status} ({url})")
                continue
            if getattr(parsed, "bozo", False):
                raw_error = str(getattr(parsed, "bozo_exception", "unbekannter Parsefehler"))
                error = re.sub(r"\s+", " ", raw_error).strip()[:240] or "unbekannter Parsefehler"
                print(f"WARNUNG: RSS-Feed ist fehlerhaft ({url}): {error}")
            if not parsed.entries:
                print(f"WARNUNG: Keine Beiträge aus {url}")
                continue
            for entry in parsed.entries[: config.get("max_items_per_feed", 35)]:
                published_tm = entry.get("published_parsed") or entry.get("updated_parsed")
                published = datetime.fromtimestamp(timegm(published_tm), tz=timezone.utc).isoformat() if published_tm else None
                if published_tm and (now - timegm(published_tm)) / 3600 > config.get("max_age_hours", 72):
                    continue
                target = entry.get("link", "")
                publisher = clean_text(entry.get("source", {}).get("title", ""), 120) if isinstance(entry.get("source"), dict) else ""
                publisher = publisher or clean_text(parsed.feed.get("title", "Unbekannt"), 120)
                title = strip_publisher_suffix(clean_text(entry.get("title", ""), 220), publisher)
                if not title or not target.startswith("https://"):
                    continue
                articles.append({
                    "title": title,
                    "url": target,
                    "summary": clean_text(entry.get("summary", "")),
                    "published": published,
                    "publisher": publisher,
                    "rss_feed": url,
                })
        except Exception as exc:
            print(f"WARNUNG: RSS-Feed nicht erreichbar ({url}): {exc}")
    # Zuerst nach redaktionellem Nutzen sortieren, dann nahe Dubletten entfernen.
    ranked = sorted(
        articles,
        key=lambda a: (
            rank(a, config["topics"]),
            not a["url"].startswith("https://news.google.com/"),
            a.get("published") or "",
        ),
        reverse=True,
    )
    unique = []
    for article in ranked:
        if not any(stories_similar(article, existing) for existing in unique):
            unique.append(article)
    return unique


def draft_post(article: dict) -> dict:
    """Die KI formuliert nur auf Basis des vorliegenden RSS-Eintrags.

    Kein Artikelvolltext, kein unabhängiger Quellenabgleich: Freigabe ist Pflicht.
    """
    signals = editorial_signals(article)
    focus = ", ".join(signal.capitalize() for signal in signals[:3]) if signals else "Kfz-Technik"
    hook = (
        f"{signals[0].capitalize()}: Was müssen Werkstätten und Autofahrer jetzt wissen?"
        if signals
        else "Was bedeutet diese Meldung konkret für Werkstätten und Autofahrer?"
    )
    draft = {
        "headline": article["title"][:100],
        "caption": (
            "TECH-MASTER | NEWS-ENTWURF (noch nicht faktengeprüft)\n\n"
            f"{article['title']}\n\n"
            f"{hook}\n\n"
            f"Redaktioneller Fokus: {focus}. Details, betroffene Modelle und technische Folgen "
            "müssen anhand der Originalquelle geprüft werden.\n\n"
            f"Originalmeldung prüfen: {article['url']}\n"
            f"Quelle: {article['publisher']}"
        ),
        "video_hook": hook,
    }
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY fehlt: Nur einfacher Quellen-Entwurf erstellt.")
        return draft
    from openai import OpenAI
    model = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
    prompt = {
        "artikel": article,
        "regel": "Nutze ausschließlich Fakten aus Titel und RSS-Zusammenfassung. "
                 "Unterstelle keine technischen Daten, die nicht genannt werden. "
                 "Formuliere sachlich auf Deutsch für Kfz-Techniker und interessierte Autofahrer. "
                 "Kein Clickbait, keine unbelegten Zahlen, keine fremden Textpassagen kopieren. "
                 "Mache bei dünner Quellenlage klar, dass ein Faktencheck noch aussteht. "
                 "Antworte ausschließlich als gültiges JSON-Objekt mit "
                 "headline (max 100 Zeichen), caption (max 1500 Zeichen), video_hook."
    }
    try:
        response = OpenAI().responses.create(
            model=model,
            instructions="Du arbeitest als vorsichtiger Redakteur für Kfz-Technik. Nur belegbare Aussagen.",
            input=json.dumps(prompt, ensure_ascii=False),
        )
        raw = response.output_text.strip()
        parsed = json.loads(raw)
        if all(isinstance(parsed.get(k), str) and parsed[k].strip() for k in draft):
            draft.update({k: parsed[k].strip() for k in draft})
            draft["caption"] += f"\n\nQuelle zur manuellen Prüfung: {article['url']}"
    except Exception as exc:
        print(f"WARNUNG: KI-Aufbereitung fehlgeschlagen ({exc}); Basisentwurf verwendet.")
    return draft


def create_shortlist(articles: list[dict], topics: list[str], destination: Path) -> None:
    """Die stärksten Themen mit Auswahlgrund für die redaktionelle Prüfung notieren."""
    lines = [
        "# Themenauswahl",
        "",
        "**Status:** Automatisch priorisiert – Originalquellen und technische Aussagen prüfen.",
        "",
    ]
    for index, article in enumerate(articles, 1):
        signals = editorial_signals(article)
        focus = ", ".join(signal.capitalize() for signal in signals) if signals else "allgemeiner Technikbezug"
        lines.extend([
            f"## {index}. {article['title']}",
            "",
            f"- **Quelle:** {article['publisher']}",
            f"- **Auswahlgrund:** {focus}",
            f"- **Priorität:** {rank(article, topics)}",
            f"- **Originalmeldung:** {article['url']}",
            "",
        ])
    destination.write_text("\n".join(lines), encoding="utf-8")


def create_card(title: str, destination: Path) -> None:
    """Eigene Textgrafik 1080×1350; keinerlei fremdes Fotomaterial."""
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGB", (1080, 1350), (11, 22, 39))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((60, 65, 1020, 1285), radius=42, fill=(20, 40, 65), outline=(44, 91, 129), width=3)
    draw.rectangle((100, 140, 125, 260), fill=(28, 195, 210))
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    try:
        headline_font = ImageFont.truetype(font_path, 68)
        brand_font = ImageFont.truetype(font_path, 48)
        small_font = ImageFont.truetype(font_path, 30)
    except OSError:
        headline_font = brand_font = small_font = ImageFont.load_default()
    draw.text((155, 155), "TECH-MASTER", font=brand_font, fill=(234, 247, 255))
    draw.text((100, 325), "KFZ | TECHNIK-NEWS", font=small_font, fill=(47, 218, 225))
    words = title.split()
    lines, line = [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=headline_font)[2] > 815 and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    y = 445
    for line in lines[:7]:
        draw.text((100, y), line, font=headline_font, fill=(255, 255, 255))
        y += 94
    draw.rounded_rectangle((100, 1110, 980, 1210), radius=18, fill=(171, 87, 20))
    draw.text((129, 1139), "ENTWURF - QUELLENCHECK OFFEN", font=small_font, fill="white")
    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination)


def create_video_script(article: dict, draft: dict, destination: Path) -> None:
    # Wöchentliches Skript, noch KEIN fertiges Video (geplant für Ausbauphase 2).
    text = f"""# Tech-Master: wöchentliches Erklärvideo (Konzept)

**Status:** ENTWURF – technische und rechtliche Prüfung erforderlich.

**Thema:** {draft['headline']}

**Einstieg (0–10 s):** {draft['video_hook']}

**Teil 1 (10–25 s):** Was wurde laut Quelle angekündigt?

**Teil 2 (25–50 s):** Technisches Prinzip anhand bestätigter Daten erklären.

**Teil 3 (50–70 s):** Bedeutung für Werkstätten und Autofahrer.

**Abschluss (70–90 s):** Fazit, offene Fragen und Quelle nennen.

**Zu prüfen:** Alle technischen Details, Herstellerangaben, Bildrechte und Terminologie.

**Quelle:** {article['url']}
"""
    destination.write_text(text, encoding="utf-8")


def run(mode: str) -> bool:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    state = load_state()
    if mode == "weekly":
        if not state.get("latest"):
            print("Noch kein täglicher Entwurf. Bitte zuerst den Daily-Workflow starten.")
            return False
        article = state["latest"]["article"]
        draft = state["latest"]["draft"]
        day_dir = OUT / datetime.now(LOCAL_TIMEZONE).strftime("%Y-%m-%d")
        day_dir.mkdir(parents=True, exist_ok=True)
        create_video_script(article, draft, day_dir / "wochenvideo-skript.md")
        print(f"Video-Konzept erstellt: {day_dir}")
        return True

    articles = read_feeds(config)
    seen = set(state.get("seen", []))
    novel = [a for a in articles if stable_key(a) not in seen]
    if not novel:
        print("Keine neue, ausreichend aktuelle Meldung gefunden; keine Inhalte erfunden.")
        return False
    candidate = novel[0]
    draft = draft_post(candidate)
    path = OUT / datetime.now(LOCAL_TIMEZONE).strftime("%Y-%m-%d")
    path.mkdir(parents=True, exist_ok=True)
    shortlist = select_shortlist(novel)
    create_shortlist(shortlist, config["topics"], path / "themenauswahl.md")
    selection = {
        "score": rank(candidate, config["topics"]),
        "signals": editorial_signals(candidate),
        "alternatives": [
            {"title": article["title"], "url": article["url"], "publisher": article["publisher"]}
            for article in shortlist[1:]
        ],
    }
    (path / "news-entwurf.json").write_text(json.dumps({"status": "PENDING_REVIEW", "selection": selection, "article": candidate, "draft": draft}, indent=2, ensure_ascii=False), encoding="utf-8")
    (path / "caption.txt").write_text(draft["caption"], encoding="utf-8")
    create_card(draft["headline"], path / "beitrag-entwurf.png")
    state["seen"] = (list(state.get("seen", [])) + [stable_key(candidate)])[-2000:]
    state["latest"] = {"article": candidate, "draft": draft}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Entwurf erstellt: {path}\n{candidate['title']}\n{candidate['url']}")
    return True


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["daily", "weekly"], default="daily")
    args = p.parse_args()
    run(args.mode)
