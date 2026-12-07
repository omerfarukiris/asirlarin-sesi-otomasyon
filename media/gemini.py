"""Gemini API: still images (generateContent) and image-to-video (Omni via Interactions API). Tracks spend."""
import base64
import datetime as dt
import json
import time
from pathlib import Path

import requests

from config import (DATA, GEMINI_IMAGE_MODEL, GEMINI_IMAGE_SIZE, IMAGE_PRICE_USD, VEO_MODEL, VEO_MONTHLY_CAP_USD, VEO_PRICE_PER_SEC,
                    VEO_SECONDS, load_json, redact, save_json, secrets)

BASE = "https://generativelanguage.googleapis.com/v1beta"
SPEND = DATA / "spend.json"


def _key():
    return secrets()["GEMINI_API_KEY"]


def _month():
    return dt.date.today().strftime("%Y-%m")


def add_spend(kind, usd):
    s = load_json(SPEND, {})
    m = s.setdefault(_month(), {"image": 0.0, "video": 0.0})
    m[kind] = round(m.get(kind, 0) + usd, 4)
    save_json(SPEND, s)


def video_budget_left():
    return VEO_MONTHLY_CAP_USD - load_json(SPEND, {}).get(_month(), {}).get("video", 0.0)


def _post(url, body, timeout):
    for attempt in range(4):
        r = requests.post(url, json=body, headers={"x-goog-api-key": _key()}, timeout=timeout)
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(20 * (attempt + 1))
            continue
        try:
            d = json.loads(r.text, strict=False)
        except ValueError:
            raise RuntimeError(f"gemini HTTP {r.status_code}")
        if r.status_code == 402:
            raise RuntimeError("Gemini ön ödemeli bakiye bitti (402). AI Studio > Billing'den kredi yüklenmeli.")
        if r.status_code >= 400:
            raise RuntimeError(redact(f"gemini {r.status_code}: {json.dumps(d)[:400]}"))
        return d
    raise RuntimeError(f"gemini retries exhausted ({r.status_code})")


def image(prompt: str, out: Path, refs=(), aspect="9:16") -> Path:
    parts = []
    for ref in refs:
        parts.append({"inlineData": {"mimeType": "image/png" if str(ref).endswith(".png") else "image/jpeg",
                                     "data": base64.b64encode(Path(ref).read_bytes()).decode()}})
    parts.append({"text": prompt})
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": dict({"aspectRatio": aspect}, **({"imageSize": GEMINI_IMAGE_SIZE} if GEMINI_IMAGE_SIZE else {}))}}
    d = _post(f"{BASE}/models/{GEMINI_IMAGE_MODEL}:generateContent", body, 180)
    add_spend("image", IMAGE_PRICE_USD)
    for c in d.get("candidates", []):
        for p in c.get("content", {}).get("parts", []):
            if "inlineData" in p:
                out.write_bytes(base64.b64decode(p["inlineData"]["data"]))
                return out
    reason = (d.get("candidates") or [{}])[0].get("finishReason") or d.get("promptFeedback")
    raise RuntimeError(f"no image returned: {reason}")


def video_from_image(img: Path, prompt: str, out: Path, seconds=VEO_SECONDS) -> Path:
    est = seconds * VEO_PRICE_PER_SEC
    mime = "image/png" if str(img).endswith(".png") else "image/jpeg"
    body = {"model": VEO_MODEL, "store": False,
            "input": [{"type": "image", "data": base64.b64encode(img.read_bytes()).decode(), "mime_type": mime},
                      {"type": "text", "text": prompt}],
            "response_format": {"type": "video", "aspect_ratio": "9:16", "resolution": "720p",
                                "duration": f"{seconds}s"}}
    d = _post(f"{BASE}/interactions", body, 900)
    tokens = (d.get("usage") or {}).get("total_output_tokens", 0)
    add_spend("video", tokens * 12 / 1e6 if tokens else est)
    for s in d.get("steps", []):
        for c in s.get("content") or []:
            if c.get("type") == "video" and c.get("data"):
                out.write_bytes(base64.b64decode(c["data"]))
                return out
    raise RuntimeError(f"no video returned (status {d.get('status')})")
