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
