"""Import the owner's songs from data/music/ekle/ into the embedded-music library.

For each file: convert to mp3, let Gemini listen to the whole song and mark the parts that work
under a narration (intro, instrumental, humming, chorus) with start seconds, add it to
data/music/embed.json as an owner track (picked first), upload it to the private release `muzik`,
then move the original out of the upload folder.

Run:  .venv/bin/python tools/muzik_ekle.py
"""
import base64
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import DATA, ROOT, load_json, save_json, secrets  # noqa: E402

INBOX = DATA / "music" / "ekle"
EMBED = DATA / "music" / "embed.json"
CACHE = DATA / "music" / "cache"
DONE = CACHE / "_asil"
EXT = {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}

PROMPT = (
    "Bu şarkı, İslam tarihi hikâyesi anlatan Instagram Reels videolarında seslendirmenin ALTINDA kısık fon müziği "
    "olarak kullanılacak (her videoda ~40-70 sn'lik bir kısmı). Şarkının TAMAMINI dikkatle dinle. Sadece JSON döndür:\n"
    '{"mood":"huzun|huzur|destan","tarz":"kısa tarif (çalgılar, vokal var mı)",'
    '"bolumler":[{"bas":saniye,"bit":saniye,"tur":"giriş|enstrümantal|mırıltı/koro|nakarat|sözlü kıta|çıkış","not":"kısa"}],'
    '"baslangiclar":[saniye,...]}\n'
    "baslangiclar: fon için en iyi 3-5 başlangıç noktası; önce sözsüz/enstrümantal ya da mırıltılı kısımlar, "
    "sonra duygusal nakarat. Her başlangıçtan sonra en az 45 sn müzik kalmalı. Saniyeleri tam sayı yaz."
)


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return "u-" + re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]


def duration(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def analyse(mp3: Path, length: float):
    small = mp3.with_suffix(".analiz.mp3")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ac", "1", "-b:a", "48k", str(small)], check=True)
    body = {"contents": [{"parts": [
        {"inline_data": {"mime_type": "audio/mp3", "data": base64.b64encode(small.read_bytes()).decode()}},
        {"text": PROMPT}]}], "generationConfig": {"responseMimeType": "application/json"}}
    r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",
                      params={"key": secrets()["GEMINI_API_KEY"]}, json=body, timeout=300).json()
    small.unlink(missing_ok=True)
    j = json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
    j = j[0] if isinstance(j, list) else j
    starts = sorted({int(s) for s in j.get("baslangiclar", []) if 0 <= int(s) <= max(0, length - 45)})
    j["baslangiclar"] = starts or [int(min(10, max(0, length - 60)))]
    if j.get("mood") not in ("huzun", "huzur", "destan"):
        j["mood"] = "huzun"
    return j


def upload(path: Path):
    if subprocess.run(["gh", "release", "view", "muzik"], cwd=ROOT, capture_output=True).returncode != 0:
        subprocess.run(["gh", "release", "create", "muzik", "--title", "muzik (otomatik)", "--notes",
                        "Fon müzikleri"], cwd=ROOT, check=True, capture_output=True)
    subprocess.run(["gh", "release", "upload", "muzik", str(path), "--clobber"], cwd=ROOT, check=True,
                   capture_output=True)


def main():
    files = sorted(p for p in INBOX.iterdir() if p.suffix.lower() in EXT)
    if not files:
        print("Klasörde şarkı yok:", INBOX)
        return
    CACHE.mkdir(parents=True, exist_ok=True)
    DONE.mkdir(parents=True, exist_ok=True)
    lib = load_json(EMBED, [])
    for src in files:
        title = src.stem.strip()
        sid = slug(title)
        mp3 = CACHE / f"{sid}.mp3"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "2", "-ar", "48000",
                        "-b:a", "192k", str(mp3)], check=True)
        length = duration(mp3)
        try:
            a = analyse(mp3, length)
        except Exception as e:  # noqa: BLE001
            print(f"  analiz olmadı ({e}); varsayılan başlangıç kullanılacak")
            a = {"mood": "huzun", "tarz": "", "bolumler": [], "baslangiclar": [int(min(10, max(0, length - 60)))]}
        upload(mp3)
        lib = [m for m in lib if m["audio_id"] != sid]
        lib.append({"audio_id": sid, "title": title, "mood": a["mood"], "heard": a.get("tarz", ""),
                    "starts": a["baslangiclar"], "sections": a.get("bolumler", []), "length": round(length),
                    "source": "kullanıcı", "priority": True, "approved": True})
        shutil.move(str(src), DONE / src.name)
        print(f"✓ {title}: {round(length)} sn, {a['mood']}, başlangıçlar {a['baslangiclar']} | {a.get('tarz', '')[:60]}")
    save_json(EMBED, lib)
    print(f"Kütüphane: {sum(1 for m in lib if m.get('priority'))} senin şarkın, "
          f"{sum(1 for m in lib if not m.get('priority'))} katalog parçası")


if __name__ == "__main__":
    main()
