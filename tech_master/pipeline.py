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


def clean_text(value: str, limit: int = 1000) -> str:
    value = re.sub(r"<[^>]*>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()[:limit]


def stable_key(article: dict) -> str:
    # Identische URLs werden wiedererkannt; keine Textpassagen ungeprüft kopieren.
    basis = article.get("url") or article.get("title", "")
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def rank(article: dict, topics: list[str]) -> int:
    text = (article["title"] + " " + article["summary"]).casefold()
    return sum(3 for term in topics if term.casefold() in text) + (2 if article.get("published") else 0)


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
                title = clean_text(entry.get("title", ""), 220)
                target = entry.get("link", "")
                if not title or not target.startswith("https://"):
                    continue
                publisher = clean_text(entry.get("source", {}).get("title", ""), 120) if isinstance(entry.get("source"), dict) else ""
                articles.append({
                    "title": title,
                    "url": target,
                    "summary": clean_text(entry.get("summary", "")),
                    "published": published,
                    "publisher": publisher or clean_text(parsed.feed.get("title", "Unbekannt"), 120),
                    "rss_feed": url,
                })
        except Exception as exc:
            print(f"WARNUNG: RSS-Feed nicht erreichbar ({url}): {exc}")
    # Priorität nach Technikbezug; bei gleichem Score neuere Nachrichten zuerst.
    unique = {stable_key(a): a for a in articles}
    return sorted(unique.values(), key=lambda a: (rank(a, config["topics"]), a.get("published") or ""), reverse=True)


def draft_post(article: dict) -> dict:
    """Die KI formuliert nur auf Basis des vorliegenden RSS-Eintrags.

    Kein Artikelvolltext, kein unabhängiger Quellenabgleich: Freigabe ist Pflicht.
    """
    draft = {
        "headline": article["title"],
        "caption": (
            "TECH-MASTER | NEWS-ENTWURF (noch nicht faktengeprüft)\n\n"
            f"{article['title']}\n\n"
            f"Originalmeldung prüfen: {article['url']}\n"
            f"Quelle: {article['publisher']}"
        ),
        "video_hook": article["title"],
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
    (path / "news-entwurf.json").write_text(json.dumps({"status": "PENDING_REVIEW", "article": candidate, "draft": draft}, indent=2, ensure_ascii=False), encoding="utf-8")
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
