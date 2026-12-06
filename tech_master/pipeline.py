"""Tech-Master: tägliche positive Kfz-Technik-News und wöchentliches Bauteil-Reel für Instagram.

Modi:
  --mode daily     News sammeln, KI-Post schreiben, Karussell rendern  → output/<datum>/news.json
  --mode weekly    Nächstes Bauteil wählen, Skript + Reel erzeugen     → output/<datum>/reel.json
  --mode publish   Fertige Inhalte des Tages über die Instagram API veröffentlichen
Medien für Instagram landen zusätzlich in site/media/<datum>/ (wird über GitHub Pages öffentlich ausgeliefert).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import design, writer

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "data" / "state.json"
OUT = ROOT / "output"
SITE = ROOT / "site"
CONFIG = ROOT / "config" / "feeds.json"
COMPONENTS = ROOT / "config" / "components.json"
CHANNEL = design.CHANNEL
LOCAL_TIMEZONE = ZoneInfo(CHANNEL.get("timezone", "Europe/Vienna"))

TITLE_STOPWORDS = {
    "als", "aus", "bei", "das", "der", "die", "ein", "eine", "einer", "erneut", "für", "gilt",
    "mehr", "mit", "nach", "noch", "und", "von", "was", "wegen", "neue", "neuer", "neues",
}
HARD_EXCLUDE = -8  # Summe negativer Signale, ab der eine Meldung nie gewählt wird


# ---------------------------------------------------------------- Hilfsfunktionen

def today() -> str:
    return datetime.now(LOCAL_TIMEZONE).strftime("%Y-%m-%d")


def clean_text(value: str, limit: int = 1000) -> str:
    value = re.sub(r"<[^>]*>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()[:limit]


def strip_publisher_suffix(title: str, publisher: str) -> str:
    if not publisher:
        return title
    return re.sub(rf"\s+-\s+{re.escape(publisher)}$", "", title, flags=re.IGNORECASE).strip()


def stable_key(article: dict) -> str:
    basis = article.get("url") or article.get("title", "")
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def term_hits(text: str, terms: dict) -> dict:
    """Begriffe als Wortanfang finden (max. 4 Zeichen Endung), z. B. 'rückruf' → 'Rückrufe'."""
    text = text.casefold()
    return {t: w for t, w in terms.items() if re.search(rf"\b{re.escape(t)}\w{{0,4}}\b", text)}


def negative_score(article: dict, config: dict) -> int:
    text = f"{article['title']} {article.get('summary', '')}"
    return sum(term_hits(text, config.get("negative_terms", {})).values())


def rank(article: dict, config: dict) -> int:
    text = f"{article['title']} {article.get('summary', '')}"
    topics = sum(1 for t in config["topics"] if t.casefold() in text.casefold())
    positive = sum(term_hits(text, config.get("positive_terms", {})).values())
    return topics + positive + negative_score(article, config) + (2 if article.get("body") else 0)


def story_tokens(article: dict) -> set[str]:
    title = strip_publisher_suffix(article.get("title", ""), article.get("publisher", ""))
    tokens = re.findall(r"[a-z0-9äöüß]+", title.casefold())
    normalized = {t[:-1] if t.endswith("s") and len(t) > 5 else t for t in tokens}
    return {t for t in normalized if len(t) > 2 and t not in TITLE_STOPWORDS}


def stories_similar(left: dict, right: dict) -> bool:
    a, b = story_tokens(left), story_tokens(right)
    if a and a == b:
        return True
    shared, union = a & b, a | b
    return len(shared) >= 3 and bool(union) and len(shared) / len(union) >= 0.4


def load_state() -> dict:
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    state.setdefault("seen", [])
    state.setdefault("posted", [])
    state.setdefault("reels_done", [])
    return state


def save_state(state: dict) -> None:
    state["seen"] = list(dict.fromkeys(state["seen"]))[-3000:]
    state["posted"] = state["posted"][-400:]
    state.pop("latest", None)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- Quellen

def read_feeds(config: dict, report: dict | None = None) -> list[dict]:
    from calendar import timegm
    import feedparser

    now = datetime.now(timezone.utc).timestamp()
    articles, health = [], []
    for url in config["rss"]:
        entry_count = 0
        try:
            parsed = feedparser.parse(url, agent=config.get("user_agent", "TechMasterNews/1.0"))
            status = getattr(parsed, "status", None)
            if isinstance(status, int) and status >= 400:
                health.append({"feed": url, "ok": False, "info": f"HTTP {status}"})
                continue
            for entry in parsed.entries[: config.get("max_items_per_feed", 40)]:
                published_tm = entry.get("published_parsed") or entry.get("updated_parsed")
                if published_tm and (now - timegm(published_tm)) / 3600 > config.get("max_age_hours", 48):
                    continue
                published = (datetime.fromtimestamp(timegm(published_tm), tz=timezone.utc).isoformat()
                             if published_tm else None)
                link = entry.get("link", "")
                source = entry.get("source")
                publisher = clean_text(source.get("title", ""), 120) if isinstance(source, dict) else ""
                publisher = publisher or clean_text(parsed.feed.get("title", "Unbekannt"), 120)
                title = strip_publisher_suffix(clean_text(entry.get("title", ""), 220), publisher)
                if not title or not link.startswith("https://"):
                    continue
                body = ""
                if entry.get("content"):
                    body = clean_text(" ".join(c.get("value", "") for c in entry["content"]), 8000)
                articles.append({"title": title, "url": link, "summary": clean_text(entry.get("summary", "")),
                                 "body": body, "published": published, "publisher": publisher})
                entry_count += 1
            health.append({"feed": url, "ok": bool(parsed.entries), "entries": entry_count})
        except Exception as exc:
            health.append({"feed": url, "ok": False, "info": str(exc)[:200]})
    if report is not None:
        report["feeds"] = health
    ranked = sorted(articles, key=lambda a: (rank(a, config), not a["url"].startswith("https://news.google.com/"),
                                              a.get("published") or ""), reverse=True)
    unique: list[dict] = []
    for article in ranked:
        if not any(stories_similar(article, existing) for existing in unique):
            unique.append(article)
    return unique


def fetch_body(article: dict, user_agent: str) -> str:
    """Artikeltext der Originalseite holen (nur Absätze), damit die KI auf Fakten aus dem Text zugreift."""
    if article.get("body") or article["url"].startswith("https://news.google.com/"):
        return article.get("body", "")
    try:
        import requests

        resp = requests.get(article["url"], headers={"User-Agent": user_agent}, timeout=20)
        if resp.status_code >= 400 or "html" not in resp.headers.get("content-type", ""):
            return ""
        paragraphs = re.findall(r"<p[^>]*>(.*?)</p>", resp.text, flags=re.S | re.I)
        text = " ".join(clean_text(p, 2000) for p in paragraphs)
        return text[:8000]
    except Exception:
        return ""


def pick_candidates(articles: list[dict], state: dict, config: dict) -> list[dict]:
    seen = set(state["seen"])
    recent_titles = [{"title": p["title"]} for p in state["posted"][-60:] if p.get("title")]
    out = []
    for a in articles:
        if stable_key(a) in seen or negative_score(a, config) <= HARD_EXCLUDE or rank(a, config) <= 0:
            continue
        if any(stories_similar(a, r) for r in recent_titles):
            continue
        out.append(a)
        if len(out) >= config.get("candidates_for_ai", 8):
            break
    return out


# ---------------------------------------------------------------- Täglicher Post

def normalize_post(post: dict, article: dict) -> dict:
    facts = [writer.clamp(f, 130) for f in post.get("facts", []) if str(f).strip()][:3]
    source_date = ""
    if article.get("published"):
        source_date = datetime.fromisoformat(article["published"]).astimezone(LOCAL_TIMEZONE).strftime("%d.%m.%Y")
    return {
        "category": writer.clamp(post.get("category", ""), 24),
        "headline": writer.clamp(post["headline"], 90),
        "subline": writer.clamp(post.get("subline", ""), 160),
        "facts": facts,
        "why_it_matters": writer.clamp(post.get("why_it_matters", ""), 380),
        "source": ", ".join(x for x in [article["publisher"], source_date] if x),
        "caption": writer.build_caption(post.get("caption", ""), post.get("hashtags", [])),
    }


def run_daily(publish_allowed: bool = True) -> dict:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    state = load_state()
    day = today()
    folder = OUT / day
    report: dict = {"date": day, "kind": "news", "status": "NO_CONTENT"}
    articles = read_feeds(config, report)
    candidates = pick_candidates(articles, state, config)
    report["candidates"] = [{"title": a["title"], "publisher": a["publisher"], "score": rank(a, config)}
                            for a in candidates]
    if not candidates:
        report["reason"] = "Keine passende neue positive Meldung gefunden – heute kein Post, nichts erfunden."
        write_json(folder / "news.json", report)
        print(report["reason"])
        return report
    for a in candidates[:5]:
        a["body"] = fetch_body(a, config.get("user_agent", "TechMasterNews/1.0"))

    if writer.ai_available():
        try:
            ai = writer.write_news_post(candidates)
        except Exception as exc:
            report.update(status="FAILED", reason=f"KI-Fehler: {exc}")
            write_json(folder / "news.json", report)
            print(report["reason"])
            return report
        idx = ai.get("chosen_index", -1)
        if not isinstance(idx, int) or not 0 <= idx < len(candidates) or len(ai.get("facts", [])) < 3:
            report["reason"] = f"KI fand keine geeignete Meldung: {ai.get('reason', '')}"
            write_json(folder / "news.json", report)
            print(report["reason"])
            return report
        article = candidates[idx]
        status = "READY"
    else:
        article = candidates[0]
        ai = {"category": "Technik", "headline": article["title"], "subline": article.get("summary", "")[:140],
              "facts": [article["title"], "Details siehe Originalquelle.", "Automatischer Entwurf ohne KI."],
              "why_it_matters": "Entwurf ohne KI-Text – nicht veröffentlichen.",
              "caption": f"{article['title']}\n\nQuelle: {article['publisher']}", "hashtags": []}
        status = "DRAFT" if CHANNEL.get("require_ai_for_publish", True) else "READY"
        report["reason"] = "ANTHROPIC_API_KEY fehlt – nur Entwurf, keine Veröffentlichung."

    post = normalize_post(ai, article)
    slides = design.news_carousel(post, folder)
    media_dir = SITE / "media" / day
    media_dir.mkdir(parents=True, exist_ok=True)
    for s in slides:
        shutil.copy2(s, media_dir / s.name)
    (folder / "caption.txt").write_text(post["caption"], encoding="utf-8")
    state["seen"].append(stable_key(article))
    save_state(state)
    report.update(status=status if publish_allowed else "DRAFT", article=article | {"body": ""}, post=post,
                  ai_reason=ai.get("reason", ""), media=[f"media/{day}/{s.name}" for s in slides])
    write_json(folder / "news.json", report)
    print(f"News-Post vorbereitet ({report['status']}): {post['headline']}")
    return report


# ---------------------------------------------------------------- Wöchentliches Reel

def next_component(state: dict) -> dict | None:
    queue = json.loads(COMPONENTS.read_text(encoding="utf-8"))["queue"]
    done = set(state["reels_done"])
    for item in queue:
        if item["component"] not in done:
            return item
    if not queue:
        return None
    # Alle Bauteile durch: von vorne, Skripte neu von der KI schreiben lassen.
    state["reels_done"] = []
    return {"component": queue[0]["component"]}


def run_weekly(publish_allowed: bool = True) -> dict:
    state = load_state()
    day = today()
    folder = OUT / day
    report: dict = {"date": day, "kind": "reel", "status": "FAILED"}
    item = next_component(state)
    if not item:
        report["reason"] = "Keine Bauteile in config/components.json"
        write_json(folder / "reel.json", report)
        return report
    script = item.get("script")
    if not script:
        if not writer.ai_available():
            report["reason"] = f"Für '{item['component']}' gibt es kein fertiges Skript und keinen ANTHROPIC_API_KEY."
            write_json(folder / "reel.json", report)
            print(report["reason"])
            return report
        script = writer.write_component_script(item["component"], item.get("notes", ""))
    from . import video

    workdir = ROOT / "build" / f"reel-{day}"
    media_dir = SITE / "media" / day
    try:
        reel = video.build_reel(script, workdir, media_dir / "reel.mp4")
        cover = design.reel_cover(script, media_dir / "reel-cover.jpg")
    except Exception as exc:
        report["reason"] = f"Video-Erstellung fehlgeschlagen: {exc}"
        write_json(folder / "reel.json", report)
        print(report["reason"])
        return report
    shutil.copy2(cover, folder / "reel-cover.jpg")
    shutil.copy2(reel, folder / "reel.mp4")  # per .gitignore nicht im Repo, aber im Actions-Artefakt
    caption = writer.build_caption(script["caption"], script.get("hashtags", []))
    (folder / "reel-caption.txt").write_text(caption, encoding="utf-8")
    state["reels_done"].append(item["component"])
    save_state(state)
    report.update(status="READY" if publish_allowed else "DRAFT", component=item["component"], script=script,
                  caption=caption, duration_s=round(video.duration(reel), 1),
                  media={"video": f"media/{day}/reel.mp4", "cover": f"media/{day}/reel-cover.jpg"})
    write_json(folder / "reel.json", report)
    print(f"Reel erstellt: {item['component']} ({report['duration_s']} s)")
    return report


# ---------------------------------------------------------------- Veröffentlichen

def wait_public(urls: list[str], timeout: int = 300) -> None:
    import requests

    deadline = time.time() + timeout
    pending = list(urls)
    while pending:
        pending = [u for u in pending if requests.head(u, timeout=20, allow_redirects=True).status_code != 200]
        if not pending:
            return
        if time.time() > deadline:
            raise RuntimeError(f"Medien nicht öffentlich erreichbar: {pending}")
        time.sleep(10)


def run_publish(kind: str, base_url: str | None = None) -> int:
    from .instagram import Instagram

    day = today()
    path = OUT / day / ("news.json" if kind == "news" else "reel.json")
    if not path.exists():
        print(f"Nichts zu veröffentlichen ({path.name} fehlt).")
        return 0
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("status") != "READY":
        print(f"Status {report.get('status')} – keine Veröffentlichung. {report.get('reason', '')}")
        return 0
    if not CHANNEL.get("publish", False):
        print("Veröffentlichung in config/channel.json deaktiviert (publish=false).")
        return 0
    if not os.getenv("INSTAGRAM_ACCESS_TOKEN"):
        print("INSTAGRAM_ACCESS_TOKEN fehlt – Inhalt bleibt als Entwurf liegen.")
        return 0
    base = (base_url or os.getenv("MEDIA_BASE_URL", "")).rstrip("/")
    if not base.startswith("https://"):
        print("MEDIA_BASE_URL fehlt – ohne öffentliche Medien-URL kann Instagram nichts abrufen.")
        return 1
    state = load_state()
    try:
        ig = Instagram()
        if kind == "news":
            urls = [f"{base}/{m}" for m in report["media"]]
            wait_public(urls)
            media_id = ig.post_carousel(urls, report["post"]["caption"])
            title = report["post"]["headline"]
        else:
            video_url, cover_url = f"{base}/{report['media']['video']}", f"{base}/{report['media']['cover']}"
            wait_public([video_url, cover_url])
            media_id = ig.post_reel(video_url, report["caption"], cover_url)
            title = report["component"]
    except Exception as exc:
        report.update(status="PUBLISH_FAILED", error=str(exc))
        write_json(path, report)
        print(f"FEHLER beim Veröffentlichen: {exc}")
        return 1
    permalink = ig.permalink(media_id)
    report.update(status="PUBLISHED", media_id=media_id, permalink=permalink,
                  published_at=datetime.now(LOCAL_TIMEZONE).isoformat())
    write_json(path, report)
    state["posted"].append({"date": day, "kind": kind, "title": title, "media_id": media_id, "permalink": permalink})
    save_state(state)
    print(f"Veröffentlicht: {title} → {permalink or media_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["daily", "weekly", "publish"], default="daily")
    p.add_argument("--kind", choices=["news", "reel"], default="news", help="nur für --mode publish")
    p.add_argument("--draft", action="store_true", help="nur erzeugen, nie veröffentlichen")
    p.add_argument("--base-url", default=None)
    args = p.parse_args(argv)
    if args.mode == "daily":
        run_daily(publish_allowed=not args.draft)
        return 0
    if args.mode == "weekly":
        return 0 if run_weekly(publish_allowed=not args.draft)["status"] in {"READY", "DRAFT"} else 1
    return run_publish(args.kind, args.base_url)


if __name__ == "__main__":
    sys.exit(main())
