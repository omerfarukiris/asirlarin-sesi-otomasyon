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
INBOXES = (INBOX, ROOT.parent / "music")   # the owner drops songs into shorts/music
EMBED = DATA / "music" / "embed.json"
CACHE = DATA / "music" / "cache"
DONE = CACHE / "_asil"
EXT = {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}

PROMPT = (
    "Bu şarkı, İslam tarihi hikâyesi anlatan Instagram Reels videolarında seslendirmenin ALTINDA kısık fon müziği "
    "olarak kullanılacak (her videoda ~40-70 sn'lik bir kısmı). Şarkının TAMAMINI dikkatle dinle. Sadece JSON döndür:\n"
    '{"mood":"huzun|huzur|destan","tarz":"kısa tarif (çalgılar, vokal var mı)",'
    '"bolumler":[{"bas":saniye,"bit":saniye,"tur":"giriş|enstrümantal|mırıltı/koro|nakarat|sözlü kıta|çıkış","not":"kısa"}],'
    '"baslangiclar":[saniye,...],"sozlu":true|false,"diller":["..."],"dini_icerik":"yok|islami|hristiyan|diger",'
    '"kilise_havasi":true|false,"uygun":true|false,"mezhep":"sunni|sii|belirsiz|yok","sii_unsur":"yok ya da ne",'
    '"siyasi":"yok ya da ne","sozler_ozet":"kısa"}\n'
    "mezhep: sözlü ilahiyse sözlerine göre. ŞİİLİĞE ÖZGÜ: Ya Hüseyin/Kerbela matemi, latmiye, noha, mersiye, 'Ali madad', "
    "Ya Ali merkezli yakarış, Hz. Ebubekir/Ömer/Osman/Aişe'ye olumsuz söz, imamet/12 imam övgüsü. Hz. Ali ve Ehl-i Beyt'e "
    "Sünni çizgide sevgi Şii sayılmaz. siyasi: parti, lider ya da siyasi slogan var mı.\n"
    "uygun: parça ağırlıkla ilahi/ney/ud/kanun/makam tınısında mı (Türk ya da Arap geleneksel)? Piyano, Batı orkestrası, "
    "epik film müziği, gitar, synth, pop ya da Noel havası öndeyse false.\n"
    "sozlu: anlaşılır kelimeli şarkı sözü var mı (sözsüz mırıltı/vokaliz = false). kilise_havasi: Latince/Gregoryen "
    "koro, hymn, org, Amen/Hallelujah/Ave gibi kilise müziğini çağrıştıran bir şey var mı.\n"
    "baslangiclar: fon için en iyi 3-5 başlangıç noktası; önce sözsüz/enstrümantal ya da mırıltılı kısımlar, "
    "sonra duygusal nakarat. Her başlangıçtan sonra en az 45 sn müzik kalmalı. Saniyeleri tam sayı yaz."
)


def soz_yasak(a):
    """Why a track must not be used (None = fine): church/Christian character, or lyrics that are neither
    Turkish nor Islamic (owner, 9 Dec 2026: "kesinlikle koyma")."""
    if a.get("kilise_havasi") or a.get("dini_icerik") in ("hristiyan", "diger"):
        return "kilise/Hristiyan havası"
    if a.get("uygun") is False:   # 9 Dec 2026 owner: only ilahi / ney / ud / makam music, no Western or Christmas feel
        return "ilahi/ney tarzı değil"
    if a.get("sozlu"):
        # 15 Dec 2026 owner: beloved ilahis are welcome (like the Saad Bagdade zikir), but only Ehl-i Sünnet:
        # never Shia propaganda, matem or politics; only Turkish/Arabic Islamic lyrics
        if a.get("mezhep") == "sii" or (a.get("sii_unsur") or "yok").strip().lower() not in ("yok", "", "none"):
            return "Şii unsur: " + str(a.get("sii_unsur") or "mezhep şii")
        if (a.get("siyasi") or "yok").strip().lower() not in ("yok", "", "none"):
            return "siyasi içerik: " + str(a.get("siyasi"))
        diller = {d.lower() for d in (a.get("diller") or [])}
        if a.get("dini_icerik") != "islami" or a.get("mezhep") != "sunni" or not diller <= {"türkçe", "arapça", "turkish", "arabic", "osmanlıca"}:
            return "sözlü parça (Sünni Türkçe/Arapça ilahi değil): " + ", ".join(sorted(diller))
    return None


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
    import tempfile
    import kasa   # never upload music in the clear: the repo is public (10 Dec 2026)
    enc = kasa.sifreli_kopya(path, Path(tempfile.mkdtemp()) / path.name)
    subprocess.run(["gh", "release", "upload", "muzik", str(enc), "--clobber"], cwd=ROOT, check=True,
                   capture_output=True)


def _stable(p: Path):
    """Wait until a file that is still being copied stops growing."""
    import time
    last = -1
    for _ in range(30):
        size = p.stat().st_size
        if size == last and size > 0:
            return True
        last = size
        time.sleep(2)
    return False


def _publish_library(titles):
    """Save the new library to the cloud repo and tell the owner on Telegram."""
    run = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)  # noqa: E731
    run("add", "data/music/embed.json")
    run("-c", "user.name=otomasyon", "-c", "user.email=otomasyon@users.noreply.github.com",
        "commit", "-m", "Müzik eklendi: " + ", ".join(titles))
    for _ in range(3):
        if run("pull", "--rebase", "-q").returncode == 0 and run("push", "-q").returncode == 0:
            break
    try:
        from publish import telegram
        telegram.send_text("🎵 Müzik kütüphanesine eklendi: " + ", ".join(titles) +
                           "\nBundan sonraki videolarda kullanılacak.")
    except Exception:  # noqa: BLE001
        pass


def main():
    files = sorted(p for d in INBOXES if d.exists() for p in d.iterdir()
                   if p.suffix.lower() in EXT and not p.name.startswith("."))
    files = [p for p in files if _stable(p)]
    if not files:
        print("Klasörde şarkı yok:", ", ".join(str(d) for d in INBOXES))
        return
    CACHE.mkdir(parents=True, exist_ok=True)
    DONE.mkdir(parents=True, exist_ok=True)
    lib = load_json(EMBED, [])
    for src in files:
        title = re.sub(r"\s*\[[^\]]+\]$", "", src.stem).strip()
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
        # 9 Dec 2026, owner: never Christian/church music or lyrics in a foreign language under an Islamic story
        yasak = soz_yasak(a)
        if yasak:
            print(f"  ✗ kullanılmayacak: {yasak}")
        upload(mp3)
        lib = [m for m in lib if m["audio_id"] != sid]
        lib.append({"audio_id": sid, "title": title, "mood": a["mood"], "heard": a.get("tarz", ""),
                    "starts": a["baslangiclar"], "sections": a.get("bolumler", []), "length": round(length),
                    "source": "kullanıcı", "priority": True, "approved": not yasak,
                    **({"soz_izin": True, "ilahi": True, "mezhep": a.get("mezhep"), "sozler": a.get("sozler_ozet", "")}
                       if a.get("sozlu") and not yasak else {}),
                    **({"blocked": {"by": "otomatik", "why": yasak}} if yasak else {})})
        shutil.move(str(src), DONE / src.name)
        print(f"✓ {title}: {round(length)} sn, {a['mood']}, başlangıçlar {a['baslangiclar']} | {a.get('tarz', '')[:60]}")
    save_json(EMBED, lib)
    _publish_library([re.sub(r"\s*\[[^\]]+\]$", "", f.stem).strip() for f in files])
    print(f"Kütüphane: {sum(1 for m in lib if m.get('priority'))} senin şarkın, "
          f"{sum(1 for m in lib if not m.get('priority'))} katalog parçası")


if __name__ == "__main__":
    main()
