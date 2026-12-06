"""Wöchentliches Erklär-Reel (1080×1920, H.264/AAC) aus Skript, Sprachausgabe und eigenen Grafiken."""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import design
from .design import CHANNEL

FPS = 30
PAUSE = 0.35  # Sekunden Pause nach jedem Abschnitt


def ffmpeg_bin(name: str = "ffmpeg") -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} nicht gefunden – bitte installieren (apt-get install ffmpeg)")
    return found


def run(cmd: list[str]) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Befehl fehlgeschlagen: {' '.join(cmd[:3])} …\n{result.stderr[-1500:]}")
    return result.stdout


def duration(path: Path) -> float:
    out = run([ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


# ---------------------------------------------------------------- Sprachausgabe

def tts_openai(text: str, path: Path) -> None:
    from openai import OpenAI

    with OpenAI().audio.speech.with_streaming_response.create(
        model=CHANNEL["openai_tts_model"],
        voice=CHANNEL["openai_tts_voice"],
        input=text,
        instructions="Sprich Hochdeutsch mit leicht österreichischer Färbung, ruhig, freundlich und klar, "
                     "wie ein erfahrener Kfz-Meister, der etwas erklärt. Zügiges Tempo.",
        response_format="mp3",
    ) as response:
        response.stream_to_file(path)


def tts_edge(text: str, path: Path) -> None:
    import edge_tts

    asyncio.run(edge_tts.Communicate(text, CHANNEL["edge_tts_voice"], rate="+8%").save(str(path)))


def speak(text: str, path: Path) -> Path:
    errors = []
    engines = [tts_openai] if os.getenv("OPENAI_API_KEY") else []
    engines.append(tts_edge)
    for engine in engines:
        try:
            engine(text, path)
            if path.exists() and path.stat().st_size > 1000:
                return path
        except Exception as exc:  # nächste Engine probieren
            errors.append(f"{engine.__name__}: {exc}")
    raise RuntimeError("Keine Sprachausgabe möglich: " + " | ".join(errors))


# ---------------------------------------------------------------- Untertitel

def subtitle_chunks(text: str, max_words: int = 7) -> list[str]:
    """Sprechtext in kurze, gut lesbare Untertitel teilen (an Satzzeichen bevorzugt)."""
    chunks, current = [], []
    for word in text.split():
        current.append(word)
        boundary = re.search(r"[.!?:;,]$", word)
        if len(current) >= max_words or (boundary and len(current) >= 4) or re.search(r"[.!?]$", word):
            chunks.append(" ".join(current))
            current = []
    if current:
        if chunks and len(current) <= 2:
            chunks[-1] += " " + " ".join(current)
        else:
            chunks.append(" ".join(current))
    return chunks


def timed_chunks(text: str, total: float) -> list[tuple[str, float]]:
    chunks = subtitle_chunks(text)
    weights = [len(c) + 8 for c in chunks]
    s = sum(weights)
    return [(c, total * w / s) for c, w in zip(chunks, weights)]


# ---------------------------------------------------------------- Zusammenbau

def parts_from_script(script: dict) -> list[tuple[str, dict]]:
    parts = [(script["hook"], {"heading": "", "bullets": []})]
    parts += [(seg["voice"], seg) for seg in script["segments"]]
    parts.append((script["outro"], {"heading": "Mehr Kfz-Technik?",
                                    "bullets": [f"Folge {CHANNEL['handle']}", "Jede Woche ein Bauteil",
                                                "Täglich Technik-News"]}))
    return parts


def build_reel(script: dict, workdir: Path, output: Path) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    ff = ffmpeg_bin()
    parts = parts_from_script(script)

    # 1) Audio je Abschnitt erzeugen und mit kurzer Pause als WAV normieren
    wavs, lengths = [], []
    for i, (voice, _) in enumerate(parts):
        mp3 = speak(voice, workdir / f"voice-{i}.mp3")
        wav = workdir / f"voice-{i}.wav"
        run([ff, "-y", "-v", "error", "-i", str(mp3), "-af", f"apad=pad_dur={PAUSE}",
             "-ar", "44100", "-ac", "2", str(wav)])
        wavs.append(wav)
        lengths.append(duration(wav))
    audio_list = workdir / "audio.txt"
    audio_list.write_text("".join(f"file '{w.name}'\n" for w in wavs), encoding="utf-8")
    voice = workdir / "voice.wav"
    run([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(audio_list), "-c", "copy", str(voice)])
    total = sum(lengths)

    # 2) Frames je Untertitel rendern
    entries, elapsed, n = [], 0.0, 0
    for (text, segment), length in zip(parts, lengths):
        for chunk, secs in timed_chunks(text, length):
            frame = design.reel_frame(script, segment, chunk, (elapsed + secs / 2) / total,
                                      workdir / f"frame-{n:03d}.png")
            entries.append((frame, secs))
            elapsed += secs
            n += 1
    frames_list = workdir / "frames.txt"
    lines = [f"file '{f.name}'\nduration {d:.3f}\n" for f, d in entries]
    lines.append(f"file '{entries[-1][0].name}'\n")
    frames_list.write_text("".join(lines), encoding="utf-8")

    # 3) Video encodieren (Reels: H.264, yuv420p, AAC, faststart)
    output.parent.mkdir(parents=True, exist_ok=True)
    run([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(frames_list), "-i", str(voice),
         "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-profile:v", "high", "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
         "-shortest", "-movflags", "+faststart", str(output)])
    return output
