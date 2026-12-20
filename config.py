"""Shared paths, secrets loading and constants. Secrets are never printed."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RUNS = ROOT / "runs"
PROMPTS = ROOT / "prompts"
ASSETS = ROOT / "assets"
SECRETS_DIR = Path.home() / ".config" / "huzur-notlar"

TZ = "Europe/Istanbul"
SLOTS = {"1": "19:00", "2": "20:00"}          # publish times (TR)
# 11 Dec 2026, owner: ONE series a day, at 19:00 (rival analysis: 19:00 is the strongest, most consistent hour).
# Block "2" stays only so older queue items keep a time; nothing new is planned there.
ANA_BLOK = "1"
AKTIF_BLOKLAR = ("1",)


def block(slot) -> str:
    """Publish block of a slot. Two series a day (owner, 6 Dec 2026): block "1" = 16:00 (12:00 until 10 Dec 2026), "2" = 20:00.
    Part 1 of a series is slot "1"/"2"; its later parts are "1p2", "1p3" … and go out with it."""
    return str(slot).split("p")[0]


def slot_time(slot) -> str:
    """Publish time of a slot. The main block can be moved by the weekly time analysis (state "yayin_saati")."""
    b = block(slot)
    if b == ANA_BLOK:
        try:
            s = json.loads((DATA / "state.json").read_text()).get("yayin_saati")
            if s and len(s) == 5 and s[2] == ":":
                return s
        except (OSError, ValueError):
            pass
    return SLOTS[b]
VIDEO_W, VIDEO_H, FPS = 1080, 1920, 30
TARGET_SECONDS = (35, 50)

# monthly cost caps (USD) – Veo falls back to motion stills when exceeded
VEO_MONTHLY_CAP_USD = 20.0
VEO_PRICE_PER_SEC = 0.07            # Gemini Omni 1.2 Flash 720p ($12/1M video tokens)
IMAGE_PRICE_USD = 0.035           # gemini-3.1-flash-lite-image (owner, 7 Dec 2026: 2K flash was too costly; budget must last to 31 Dec)

GEMINI_IMAGE_MODEL = "gemini-3.1-flash-lite-image"
GEMINI_IMAGE_SIZE = ""             # lite draws 768x1376; media/render.py upscales and sharpens it for free
VEO_MODEL = "gemini-omni-1.2-flash"   # via Interactions API (Veo 3.1 preview shut down)
VEO_SECONDS = 6
ELEVEN_VOICE_NAME = "Seyfullah Kartal"
ELEVEN_MODEL = "eleven_v3"

STYLE_PREFIX = (
    "Warm hand-painted 2D storybook illustration, rich painterly brushwork, soft cinematic lighting, "
    "historical Islamic world setting, vertical 9:16 composition, no text, no letters, no watermark. "
)
SACRED_RULES = (
    "Never depict any prophet, angel, or the Prophet Muhammad in any form; represent a prophet only as a "
    "column of soft white-gold light (nur), never a body, silhouette, hand or shadow. Male companions (sahabe) "
    "may be painted as dignified stylized figures but their FACE IS NEVER VISIBLE: seen from behind, distant "
    "silhouette, face turned away or hidden in deep shadow / under a turban cloth, or a close-up of hands and "
    "objects. Women of the sahabe, ehl-i beyt women, Hz. Meryem and the Prophet's wives and daughters appear only "
    "as a smaller warm amber light, never as a body. Crowds are distant or seen from behind with no faces; women "
    "are fully covered. Named Muslim heroes who are not sahabe may be shown stylized."
)


SECRET_KEYS = ("ELEVENLABS_API_KEY", "GEMINI_API_KEY", "META_APP_ID", "META_APP_SECRET", "FB_PAGE_ID",
               "IG_USER_ID", "META_PAGE_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "CF_ACCOUNT_ID", "CF_API_TOKEN",
               "HF_TOKEN")
CLOUD = os.environ.get("HUZUR_CLOUD") == "1"   # running on GitHub Actions


def secrets() -> dict:
    env = {k: os.environ[k] for k in SECRET_KEYS if os.environ.get(k)}
    for f in SECRETS_DIR.glob("*.env"):
        for line in f.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    os.replace(tmp, path)


def redact(text: str) -> str:
    for v in secrets().values():
        if v and len(v) > 8:
            text = text.replace(v, "***")
    return text
