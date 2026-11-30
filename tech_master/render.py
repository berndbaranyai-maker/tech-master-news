"""Render original text graphics and a silent, captioned 9:16 MP4 using FFmpeg.

Input: a checked editorial JSON with headline, slides [{title, text}], sources,
caption and media. The rendering itself does not fact-check or publish content.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
INK, WHITE, MINT = "#0c1422", "#edf4fa", "#53edd0"


def lines(draw, text, font, width):
    result, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if draw.textlength(candidate, font=font) > width and line:
            result.append(line)
            line = word
        else:
            line = candidate
    return result + ([line] if line else [])


def card(title, body, index, total, height=1350, illustration="battery"):
    image = Image.new("RGB", (1080, height), INK)
    draw = ImageDraw.Draw(image)
    offset = 220 if height == 1920 else 0
    draw.rounded_rectangle((65, 72 + offset, 330, 121 + offset), 24, fill=MINT)
    draw.text((87, 82 + offset), "TECH MASTER NEWS", fill=INK, font=ImageFont.truetype(BOLD, 21))
    draw.text((65, 155 + offset), "AUTOS / TECHNIK ERKLÄRT", fill=MINT, font=ImageFont.truetype(FONT, 25))
    y = 260 + offset
    font = ImageFont.truetype(BOLD, 76)
    for line in lines(draw, title, font, 945):
        draw.text((65, y), line, fill=WHITE, font=font)
        y += 96
    y += 55
    font = ImageFont.truetype(FONT, 39)
    for line in lines(draw, body, font, 930):
        draw.text((65, y), line, fill="#a8bacb", font=font)
        y += 57
    if y > height - 230:
        raise ValueError("Text exceeds safe card area; shorten copy")
    # Original schematic, not a reproduction of a source image or measured data.
    by = height - 405
    if illustration == "roofbox":
        draw.rounded_rectangle((220, by, 820, by + 55), 24, outline=MINT, width=5)
        draw.line((160, by + 88, 900, by + 88), fill="#758ba2", width=5)
        for x in (320, 720):
            draw.line((x, by + 55, x, by + 88), fill=MINT, width=5)
    elif illustration == "light":
        draw.rounded_rectangle((110, by + 10, 300, by + 90), 30, outline=MINT, width=5)
        for dy in (15, 50, 85):
            draw.line((330, by + dy, 860, by + dy), fill=MINT, width=5)
        draw.line((600, by, 580, by + 35, 620, by + 65, 600, by + 100), fill="#758ba2", width=7)
    elif illustration == "camera":
        draw.rounded_rectangle((110, by + 10, 930, by + 90), 18, outline="#33465c", width=4)
        draw.ellipse((470, by + 15, 540, by + 85), outline=MINT, width=5)
        draw.line((410, by + 15, 320, by), fill=MINT, width=4)
        draw.line((600, by + 15, 690, by), fill=MINT, width=4)
    elif illustration == "key":
        draw.ellipse((100, by + 10, 180, by + 90), outline=MINT, width=6)
        draw.line((180, by + 50, 920, by + 50), fill=MINT, width=6)
        for x in (770, 840, 910):
            draw.line((x, by + 50, x, by + 85), fill=MINT, width=6)
    elif illustration == "brake":
        for x in (240, 520, 800):
            draw.ellipse((x - 48, by, x + 48, by + 96), outline=MINT, width=5)
            draw.ellipse((x - 12, by + 36, x + 12, by + 60), outline="#758ba2", width=3)
            draw.rounded_rectangle((x + 25, by + 15, x + 60, by + 80), 8, fill="#33465c")
    elif illustration == "engine":
        draw.rounded_rectangle((70, by, 965, by + 100), 18, outline="#33465c", width=4)
        for x in (210, 470, 730):
            draw.rectangle((x, by + 20, x + 90, by + 55), outline=MINT, width=4)
            draw.line((x + 45, by + 55, x + 45, by + 82), fill=MINT, width=5)
    elif illustration == "tread":
        draw.rounded_rectangle((70, by, 965, by + 100), 18, fill="#24344a")
        for x in range(90, 940, 85):
            draw.line((x, by + 8, x + 27, by + 50, x, by + 92), fill=MINT, width=7)
    else:
        draw.rounded_rectangle((70, by, 940, by + 100), 18, outline="#33465c", width=4)
        draw.rectangle((945, by + 30, 965, by + 70), fill="#33465c")
        for n in range(5):
            draw.rounded_rectangle((90 + n * 166, by + 17, 235 + n * 166, by + 83), 9,
                                   fill=MINT if n < index else "#24344a")
    draw.text((65, height - 250), "Schematische Grafik • keine Messwerte", fill="#758ba2", font=ImageFont.truetype(FONT, 22))
    draw.line((65, height - 185, 1015, height - 185), fill="#33465c", width=2)
    draw.text((65, height - 150), "@woo.tech.master", fill=WHITE, font=ImageFont.truetype(BOLD, 25))
    draw.text((925, height - 150), f"{index:02}/{total:02}", fill=MINT, font=ImageFont.truetype(FONT, 25))
    return image


def render(path: Path, video=False):
    post = json.loads(path.read_text(encoding="utf-8"))
    if post.get("status") != "PENDING_REVIEW":
        raise ValueError("Render a pending draft; edits require fresh approval")
    media = []
    for i, slide in enumerate(post["slides"], 1):
        name = f"slide-{i:02}.png"
        card(slide["title"], slide["text"], i, len(post["slides"]), illustration=post.get("illustration", "battery")).save(path.parent / name)
        media.append(name)
    if video:
        for i, slide in enumerate(post["slides"], 1):
            card(slide["title"], slide["text"], i, len(post["slides"]), 1920, illustration=post.get("illustration", "battery")).save(path.parent / f"scene-{i:02}.png")
        # Relative generated filenames only; subprocess does not invoke a shell.
        listing = []
        for i in range(1, len(post["slides"]) + 1):
            listing += [f"file 'scene-{i:02}.png'", "duration 7"]
        listing += [f"file 'scene-{len(post['slides']):02}.png'"]
        (path.parent / "scenes.txt").write_text("\n".join(listing) + "\n")
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", "scenes.txt", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                        "-t", str(7 * len(post["slides"])), "-vf", "fps=30,format=yuv420p",
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-c:a", "aac",
                        "-movflags", "+faststart", "reel.mp4"], cwd=path.parent, check=True)
        media = ["reel.mp4"]
    post["media"] = media
    path.write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rendered {path}: {', '.join(media)}. Awaiting manual approval.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("post", type=Path)
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    render(args.post.resolve(), args.video)
