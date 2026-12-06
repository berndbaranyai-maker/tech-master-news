"""Eigenes Tech-Master-Design: Karussell-Slides (1080×1350) und Reel-Frames (1080×1920).

Alles wird aus Text und Formen gezeichnet, es werden keine fremden Fotos oder Logos verwendet.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets" / "fonts"
CHANNEL = json.loads((ROOT / "config" / "channel.json").read_text(encoding="utf-8"))
C = {k: tuple(v) for k, v in CHANNEL["colors"].items()}

POST_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
MARGIN = 90


@lru_cache(maxsize=None)
def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONTS / f"Inter-{weight}.otf"
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default(size)


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in str(text).split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if line and draw.textlength(candidate, font=fnt) > max_width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return [line for line in lines if line] or [""]


def fit_text(draw, text: str, weight: str, max_width: int, max_lines: int, start: int, minimum: int):
    """Größte Schrift wählen, bei der der Text in max_lines Zeilen passt."""
    size = start
    while size > minimum:
        fnt = font(weight, size)
        lines = wrap(draw, text, fnt, max_width)
        if len(lines) <= max_lines:
            return fnt, lines
        size -= 4
    fnt = font(weight, minimum)
    lines = wrap(draw, text, fnt, max_width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" ,.;:") + " …"
    return fnt, lines


def draw_lines(draw, xy, lines, fnt, fill, spacing=1.18) -> int:
    x, y = xy
    step = int(fnt.size * spacing)
    for line in lines:
        draw.text((x, y), line, font=fnt, fill=fill)
        y += step
    return y


def background(size) -> Image.Image:
    """Dunkler Hintergrund mit feinem Blueprint-Raster und Akzent-Leuchten."""
    w, h = size
    img = Image.new("RGB", size, C["bg"])
    glow = Image.new("RGB", size, C["bg"])
    gd = ImageDraw.Draw(glow)
    for i in range(12, 0, -1):
        r = int(w * 0.07 * i)
        shade = tuple(int(C["bg"][j] + (C["panel"][j] - C["bg"][j]) * (1 - i / 12)) for j in range(3))
        gd.ellipse((w - r, -r, w + r, r), fill=shade)
    img = Image.blend(img, glow, 0.9)
    d = ImageDraw.Draw(img)
    grid = tuple(min(255, c + 9) for c in C["bg"])
    for x in range(0, w, 60):
        d.line((x, 0, x, h), fill=grid, width=1)
    for y in range(0, h, 60):
        d.line((0, y, w, y), fill=grid, width=1)
    return img


def logo(draw, x: int, y: int, scale: float = 1.0) -> None:
    """Wortmarke: Sechseck mit 'TM' + Markenname."""
    s = int(56 * scale)
    cx, cy = x + s // 2, y + s // 2
    pts = [(cx + s // 2 * dx, cy + s // 2 * dy) for dx, dy in
           [(0, -1), (0.87, -0.5), (0.87, 0.5), (0, 1), (-0.87, 0.5), (-0.87, -0.5)]]
    draw.polygon(pts, fill=C["accent"])
    tm = font("ExtraBold", int(22 * scale))
    tw = draw.textlength("TM", font=tm)
    draw.text((cx - tw / 2, cy - tm.size * 0.62), "TM", font=tm, fill=C["bg"])
    draw.text((x + s + int(18 * scale), y + int(8 * scale)), CHANNEL["brand"],
              font=font("ExtraBold", int(34 * scale)), fill=C["text"])


def chip(draw, x: int, y: int, text: str, fill=None, color=None, size: int = 26) -> int:
    fnt = font("Bold", size)
    tw = draw.textlength(text, font=fnt)
    pad_x, h = int(size * 0.8), int(size * 1.9)
    draw.rounded_rectangle((x, y, x + tw + 2 * pad_x, y + h), radius=h // 2, fill=fill or C["accent"])
    draw.text((x + pad_x, y + (h - size) / 2 - size * 0.12), text, font=fnt, fill=color or C["bg"])
    return int(x + tw + 2 * pad_x)


def footer(draw, size, page: int | None = None, total: int | None = None, hint: str | None = None) -> None:
    w, h = size
    y = h - 110
    draw.line((MARGIN, y - 30, w - MARGIN, y - 30), fill=C["panel"], width=2)
    draw.text((MARGIN, y), CHANNEL["handle"], font=font("SemiBold", 28), fill=C["muted"])
    if hint:
        fnt = font("Bold", 28)
        tw = draw.textlength(hint, font=fnt)
        draw.text((w - MARGIN - tw, y), hint, font=fnt, fill=C["accent"])
    elif page and total:
        dot_x = w - MARGIN - total * 30
        for i in range(1, total + 1):
            fill = C["accent"] if i == page else C["panel"]
            draw.ellipse((dot_x, y + 8, dot_x + 16, y + 24), fill=fill)
            dot_x += 30


def save_jpeg(img: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "JPEG", quality=92, optimize=True, progressive=False)
    return path


# ---------------------------------------------------------------- News-Karussell

def news_cover(post: dict, path: Path) -> Path:
    img = background(POST_SIZE)
    d = ImageDraw.Draw(img)
    w, h = POST_SIZE
    logo(d, MARGIN, 80)
    end = chip(d, MARGIN, 230, "TECH-NEWS")
    if post.get("category"):
        chip(d, end + 16, 230, post["category"].upper()[:28], fill=C["panel"], color=C["accent"])
    max_w = w - 2 * MARGIN
    fnt, lines = fit_text(d, post["headline"], "ExtraBold", max_w, 5, 92, 58)
    y = draw_lines(d, (MARGIN, 360), lines, fnt, C["text"], 1.12)
    d.rectangle((MARGIN, y + 30, MARGIN + 140, y + 40), fill=C["accent2"])
    sub_f, sub_lines = fit_text(d, post.get("subline", ""), "Regular", max_w, 4, 40, 32)
    draw_lines(d, (MARGIN, y + 80), sub_lines, sub_f, C["muted"], 1.3)
    footer(d, POST_SIZE, hint="Wischen für Details  →")
    return save_jpeg(img, path)


def news_facts(post: dict, path: Path, page: int = 2, total: int = 3) -> Path:
    img = background(POST_SIZE)
    d = ImageDraw.Draw(img)
    w, _ = POST_SIZE
    logo(d, MARGIN, 80, 0.8)
    d.text((MARGIN, 200), "DAS IST NEU", font=font("ExtraBold", 64), fill=C["accent"])
    y = 330
    facts = [f for f in post.get("facts", []) if f][:3]
    for i, fact in enumerate(facts, 1):
        d.rounded_rectangle((MARGIN, y, w - MARGIN, y + 230), radius=28, fill=C["panel"])
        num_f = font("ExtraBold", 70)
        d.text((MARGIN + 36, y + 30), f"{i}", font=num_f, fill=C["accent2"])
        fnt, lines = fit_text(d, fact, "SemiBold", w - 2 * MARGIN - 160, 4, 40, 28)
        block_h = len(lines) * int(fnt.size * 1.25)
        draw_lines(d, (MARGIN + 130, y + (230 - block_h) // 2), lines, fnt, C["text"], 1.25)
        y += 260
    footer(d, POST_SIZE, page, total)
    return save_jpeg(img, path)


def news_why(post: dict, path: Path, page: int = 3, total: int = 3) -> Path:
    img = background(POST_SIZE)
    d = ImageDraw.Draw(img)
    w, h = POST_SIZE
    logo(d, MARGIN, 80, 0.8)
    d.text((MARGIN, 200), "WARUM DAS ZÄHLT", font=font("ExtraBold", 64), fill=C["accent"])
    fnt, lines = fit_text(d, post.get("why_it_matters", ""), "SemiBold", w - 2 * MARGIN, 8, 50, 34)
    y = draw_lines(d, (MARGIN, 340), lines, fnt, C["text"], 1.3)
    src = f"Quelle: {post.get('source', '')}".strip()
    src_f, src_lines = fit_text(d, src, "Regular", w - 2 * MARGIN, 2, 28, 22)
    draw_lines(d, (MARGIN, max(y + 50, 900)), src_lines, src_f, C["muted"])
    d.rounded_rectangle((MARGIN, h - 330, w - MARGIN, h - 190), radius=30, fill=C["accent"])
    cta = f"Folge {CHANNEL['handle']} für täglich Kfz-Technik"
    cta_f, cta_lines = fit_text(d, cta, "ExtraBold", w - 2 * MARGIN - 80, 2, 38, 26)
    block_h = len(cta_lines) * int(cta_f.size * 1.2)
    draw_lines(d, (MARGIN + 40, h - 260 - block_h // 2), cta_lines, cta_f, C["bg"], 1.2)
    footer(d, POST_SIZE, page, total)
    return save_jpeg(img, path)


def news_carousel(post: dict, folder: Path) -> list[Path]:
    return [
        news_cover(post, folder / "slide-1.jpg"),
        news_facts(post, folder / "slide-2.jpg"),
        news_why(post, folder / "slide-3.jpg"),
    ]


# ---------------------------------------------------------------- Reel-Frames

def reel_frame(script: dict, segment: dict, subtitle: str, progress: float, path: Path) -> Path:
    img = background(REEL_SIZE)
    d = ImageDraw.Draw(img)
    w, h = REEL_SIZE
    logo(d, MARGIN, 120)
    chip(d, MARGIN, 250, "BAUTEIL DER WOCHE")
    name_f, name_lines = fit_text(d, script["component"], "ExtraBold", w - 2 * MARGIN, 2, 96, 64)
    y = draw_lines(d, (MARGIN, 350), name_lines, name_f, C["text"], 1.08)
    d.rectangle((MARGIN, y + 20, MARGIN + 140, y + 30), fill=C["accent2"])
    y += 90
    head = segment.get("heading", "")
    if head:
        head_f, head_lines = fit_text(d, head, "Bold", w - 2 * MARGIN, 2, 54, 40)
        y = draw_lines(d, (MARGIN, y), head_lines, head_f, C["accent"], 1.15) + 30
    for bullet in segment.get("bullets", [])[:4]:
        b_f, b_lines = fit_text(d, bullet, "SemiBold", w - 2 * MARGIN - 70, 3, 44, 32)
        d.ellipse((MARGIN, y + 14, MARGIN + 22, y + 36), fill=C["accent2"])
        y = draw_lines(d, (MARGIN + 50, y), b_lines, b_f, C["text"], 1.22) + 26
    if subtitle:
        # Untertitel im unteren Drittel, außerhalb der Instagram-Bedienelemente.
        s_f, s_lines = fit_text(d, subtitle, "Bold", w - 2 * MARGIN - 60, 3, 50, 38)
        line_h = int(s_f.size * 1.25)
        box_h = len(s_lines) * line_h + 60
        top = 1380 - box_h
        d.rounded_rectangle((MARGIN, top, w - MARGIN, top + box_h), radius=26, fill=(0, 0, 0))
        yy = top + 30
        for line in s_lines:
            tw = d.textlength(line, font=s_f)
            d.text(((w - tw) / 2, yy), line, font=s_f, fill=C["text"])
            yy += line_h
    bar_y = 1470
    d.rounded_rectangle((MARGIN, bar_y, w - MARGIN, bar_y + 12), radius=6, fill=C["panel"])
    d.rounded_rectangle((MARGIN, bar_y, MARGIN + max(12, int((w - 2 * MARGIN) * progress)), bar_y + 12),
                        radius=6, fill=C["accent"])
    d.text((MARGIN, bar_y + 40), CHANNEL["handle"], font=font("SemiBold", 32), fill=C["muted"])
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG")
    return path


def reel_cover(script: dict, path: Path) -> Path:
    img = background(REEL_SIZE)
    d = ImageDraw.Draw(img)
    w, h = REEL_SIZE
    logo(d, MARGIN, 300, 1.2)
    chip(d, MARGIN, 520, "BAUTEIL DER WOCHE", size=34)
    name_f, name_lines = fit_text(d, script["component"], "ExtraBold", w - 2 * MARGIN, 3, 130, 80)
    y = draw_lines(d, (MARGIN, 660), name_lines, name_f, C["text"], 1.05)
    d.rectangle((MARGIN, y + 30, MARGIN + 180, y + 44), fill=C["accent2"])
    hook_f, hook_lines = fit_text(d, script.get("cover_text") or script.get("hook", ""), "SemiBold",
                                  w - 2 * MARGIN, 4, 54, 40)
    draw_lines(d, (MARGIN, y + 100), hook_lines, hook_f, C["muted"], 1.25)
    d.text((MARGIN, 1500), "In 60 Sekunden erklärt", font=font("Bold", 44), fill=C["accent"])
    return save_jpeg(img, path)
