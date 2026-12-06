"""ElevenLabs TTS with character timestamps -> mp3 + word timings (audio tags removed from subtitles)."""
import base64
import re
from pathlib import Path

import requests

from config import ELEVEN_MODEL, redact, secrets

VOICE_ID = "mF7tIc9VLrznhGooGjaT"  # Seyfullah Kartal - Deep and Muffled
TAG = re.compile(r"\[[^\]]*\]")


def tts(text: str, out: Path, stability=0.4, similarity=0.75):
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}/with-timestamps?output_format=mp3_44100_128",
        headers={"xi-api-key": secrets()["ELEVENLABS_API_KEY"]},
        json={"text": text, "model_id": ELEVEN_MODEL, "language_code": "tr",
              "voice_settings": {"stability": stability, "similarity_boost": similarity}},
        timeout=300)
    if r.status_code >= 400:
        raise RuntimeError(redact(f"elevenlabs {r.status_code}: {r.text[:300]}"))
    d = r.json()
    out.write_bytes(base64.b64decode(d["audio_base64"]))
    al = d.get("normalized_alignment") or d["alignment"]
    return words_from_alignment(al["characters"], al["character_start_times_seconds"],
                                al["character_end_times_seconds"])


def words_from_alignment(chars, starts, ends):
    """Group characters into words, dropping [audio tags]."""
    words, cur, s0, e0, in_tag = [], "", None, None, False
    for ch, s, e in zip(chars, starts, ends):
        if ch == "[":
            in_tag = True
        if in_tag:
            if ch == "]":
                in_tag = False
            continue
        if ch.isspace():
            if cur.strip():
                words.append({"w": cur.strip(), "s": round(s0, 3), "e": round(e0, 3)})
            cur, s0 = "", None
            continue
        if s0 is None:
            s0 = s
        cur += ch
        e0 = e
    if cur.strip():
        words.append({"w": cur.strip(), "s": round(s0, 3), "e": round(e0, 3)})
    # punctuation-only tokens (e.g. "...") attach to previous word
    out = []
    for w in words:
        if out and not re.search(r"\w", w["w"]):
            out[-1]["w"] += w["w"]
            out[-1]["e"] = w["e"]
        else:
            out.append(w)
    return out


def credits_left():
    r = requests.get("https://api.elevenlabs.io/v1/user/subscription",
                     headers={"xi-api-key": secrets()["ELEVENLABS_API_KEY"]}, timeout=30).json()
    return r.get("character_limit", 0) - r.get("character_count", 0)


def subscription():
    """(credits_left, reset_date) of the ElevenLabs plan."""
    import datetime as dt
    r = requests.get("https://api.elevenlabs.io/v1/user/subscription",
                     headers={"xi-api-key": secrets()["ELEVENLABS_API_KEY"]}, timeout=30).json()
    reset = r.get("next_character_count_reset_unix")
    return (r.get("character_limit", 0) - r.get("character_count", 0),
            dt.datetime.fromtimestamp(reset).date() if reset else None)


def tighten(mp3: Path, words, gap=0.45, long_gap=0.7, floor_db=-38):
    """Shorten the dead air ElevenLabs leaves between sentences (0.6-1.4 s) so the story flows like the
    rivals' narration. Sentence ends keep ~0.45 s, dramatic stops ('...', ':', '?', '!') ~0.7 s (owner, 6 Dec: let it breathe).
    Rewrites the mp3 in place and returns the word timings shifted to match."""
    import subprocess
    import numpy as np
    sr = 44100
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.float32).copy()
    det = subprocess.run(["ffmpeg", "-v", "info", "-i", str(mp3), "-af",
                          f"silencedetect=noise={floor_db}dB:d=0.25", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", det)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", det)]
    cuts = []  # (start, end) of audio to remove
    for s, e in zip(starts, ends):
        if s < 0.05:  # leading silence: keep a tiny bit
            cuts.append((0.0, max(0.0, e - 0.05)))
            continue
        before = [w for w in words if w["e"] <= s + 0.05]
        keep = long_gap if before and re.search(r"(\.\.\.|…|[:?!])\W*$", before[-1]["w"]) else gap
        if e - s > keep + 0.05:
            mid = (s + e) / 2
            cuts.append((mid - (e - s - keep) / 2, mid + (e - s - keep) / 2))
    if not cuts:
        return words
    fade = int(0.012 * sr)
    pieces, last = [], 0
    for s, e in cuts:
        i, j = int(s * sr), int(e * sr)
        seg = a[last:i].copy()
        if len(seg) > 2 * fade:
            seg[-fade:] *= np.linspace(1, 0, fade)
            if last:
                seg[:fade] *= np.linspace(0, 1, fade)
        pieces.append(seg)
        last = j
    tail = a[last:].copy()
    if len(tail) > fade:
        tail[:fade] *= np.linspace(0, 1, fade)
    pieces.append(tail)
    out = np.concatenate(pieces).astype(np.float32)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    "-b:a", "160k", str(mp3)], input=out.tobytes(), check=True)

    def shift(t):
        removed = 0.0
        for s, e in cuts:
            if t >= e:
                removed += e - s
            elif t > s:
                return round(s - removed, 3)
        return round(t - removed, 3)
    return [dict(w, s=shift(w["s"]), e=shift(w["e"])) for w in words]
