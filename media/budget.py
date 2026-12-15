"""Spread the prepaid Gemini balance and ElevenLabs monthly credits evenly over the planned videos.

Gemini is prepaid (1500 TL ≈ $29.5 loaded 2026-12-05, no auto-reload): when it hits 0 the API stops.
Rule: images always come first; the live (Omni) scene is added only when the remaining balance,
after reserving image money for every video left in the horizon, still covers it.
"""
import datetime as dt

from config import DATA, load_json, save_json

BUDGET = DATA / "budget.json"
DEFAULT = {
    "gemini_loaded_usd": 29.5,          # 1500 TRY prepaid on 2026-12-05
    "gemini_loaded_on": "2026-12-05",
    "horizon_end": "2026-12-31",        # owner, 7 Dec 2026: the balance must last to the end of the month
    "videos_per_day": 4.5,          # two series a day (6 Dec 2026)
    "image_cost_per_video": 0.16,       # ~4 lite paintings + a retry now and then
    "omni_cost": 0.42,                  # 6 s, 720p
    "reserve_usd": 1.5,                 # keep for redo requests
}


def cfg():
    c = load_json(BUDGET, None)
    if not c:
        c = DEFAULT.copy()
        save_json(BUDGET, c)
    return c


def gemini_spent_since_load():
    c = cfg()
    spend = load_json(DATA / "spend.json", {})
    total = 0.0
    for month, v in spend.items():
        if month >= c["gemini_loaded_on"][:7]:
            total += v.get("image", 0) + v.get("video", 0)
    return total


def gemini_left():
    return cfg()["gemini_loaded_usd"] - gemini_spent_since_load()


def videos_left(today=None):
    c = cfg()
    today = today or dt.date.today()
    days = max((dt.date.fromisoformat(c["horizon_end"]) - today).days, 1)
    return days * c["videos_per_day"]


def omni_allowed(part=1, today=None, slot="2"):
    """Live scene: one a day (owner, 6 Dec 2026: two series a day, "canlı sahneleri biraz azalt") -
    only in part 1 of the 20:00 series, and only while a week of images stays paid for."""
    if part != 1 or str(slot).split("p")[0] != "1":   # 11 Dec 2026: one series a day (block "1", 19:00)
        return False
    c = cfg()
    # 15 Dec 2026 (owner: one month fully automatic, no new money): a live scene only while the pictures of
    # every video up to horizon_end stay paid for (was: one week)
    spare = gemini_left() - c["reserve_usd"] - videos_left(today) * c["image_cost_per_video"]
    return spare >= c["omni_cost"]


def max_new_images(today=None):
    """New paintings one video may use so the balance lasts to horizon_end (7 Dec 2026: ~4).
    Every painting costs IMAGE_PRICE_USD, and ~1 in 4 gets redrawn after the QA check."""
    from config import IMAGE_PRICE_USD
    c = cfg()
    money = gemini_left() - c["reserve_usd"]
    n = int(money / max(videos_left(today), 1) / (IMAGE_PRICE_USD * 1.25))
    return max(3, min(8, n))


def status_lines():
    c = cfg()
    left = gemini_left()
    return [f"Gemini bakiye ≈ ${left:.2f} / ${c['gemini_loaded_usd']:.2f} "
            f"({videos_left()} video için, video başı ≈ ${left / max(videos_left(), 1):.2f})"]
