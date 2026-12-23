"""Background music embedded in the video itself, like the rivals' "Orijinal ses".

Instagram ignores `audio_configuration` for tracks outside its API catalog (6 Dec 2026: the first post
went out silent), and every top rival bakes the music into the file. So the narrated video
(`reel_voice.mp4`) gets a soft bed mixed under the voice -> `reel.mp4`.

Tracks: Instagram's licensed audio catalog (ig_audio download_url), chosen to match the rivals'
beds (wordless ilahi / choir humming, ney, ud, strings). The files are kept as release assets
(tag `muzik`) and cached in data/music/cache/.
"""
import json
import random
import subprocess
from pathlib import Path

from config import DATA, ROOT, load_json

EMBED = DATA / "music" / "embed.json"
CACHE = DATA / "music" / "cache"
TAG = "muzik"
OWN_SHARE = 1.0      # priority tracks only (8 Dec 2026: the owner picked 22 catalog tracks; own songs are the fallback)
BED_LUFS = -26        # 9 Dec 2026 owner: "müzik sesini birazcık artır" (was -30; rivals ~10 dB under the voice)


def library():
    return [m for m in load_json(EMBED, []) if m.get("approved") is not False]


def track_file(m) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{m['audio_id']}.mp3"
    if not f.exists():
        subprocess.run(["gh", "release", "download", TAG, "-p", f.name, "-D", str(CACHE), "--clobber"],
                       cwd=ROOT, check=True, capture_output=True)
        import kasa   # music is stored encrypted (the repo is public, 10 Dec 2026)
        kasa.coz(f)
    return f


def pick(mood="huzun", exclude=(), recent=()):
    """The owner's own songs come first (4 times out of 5 when there are any); catalog tracks fill in.
    Each pick also chooses one of the song's marked start points, so the same song sounds different."""
    def pool(tracks):
        p = [m for m in tracks if m["audio_id"] not in set(exclude) | set(recent)] or \
            [m for m in tracks if m["audio_id"] not in set(exclude)]
        return [m for m in p if m.get("mood") == mood] or p
    lib = library()
    own, cat = pool([m for m in lib if m.get("priority")]), pool([m for m in lib if not m.get("priority")])
    choice = own if own and (random.random() < OWN_SHARE or not cat) else (cat or own)
    if not choice:
        return None
    m = dict(random.choice(choice))
    start = best_start(m, mood, avoid=recent_starts(m["audio_id"]))
    if start is not None:
        m["start"] = start
    return m


MOOD_WORDS = {"huzun": ("duygusal", "dingin", "sakin", "solo", "hüzün", "melankol", "yavaş"),
              "huzur": ("dingin", "sakin", "huzur", "solo", "yumuşak", "yavaş"),
              "destan": ("epik", "coşku", "yükselen", "ritim", "davul", "dramatik", "güçlü"),
              "gerilim": ("gerilim", "dramatik", "ritim", "davul", "karanlık")}
BED_TYPES = ("enstrümantal", "mırıltı/koro", "giriş")   # under a voice: no sung verses, no outro


SOZ_KONTROL = DATA / "music" / "soz_kontrol.json"


def soz_var(music, dur=95.0):
    """Does the part of the track that will play contain singing with words (any language)? Gemini listens to
    exactly that part (owner, 10 Dec 2026: "sözlü olmasın"). Cached per track and start. Unknown -> False."""
    key = f"{music['audio_id']}@{int(music.get('start', 0))}"
    cache = load_json(SOZ_KONTROL, {})
    if key in cache:
        return cache[key]
    try:
        import base64
        import tempfile
        import requests
        from config import secrets
        src = track_file(music)
        tmp = Path(tempfile.mkdtemp()) / "parca.mp3"
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", str(music.get("start", 0)), "-t", str(dur),
                        "-i", str(src), "-ac", "1", "-b:a", "48k", str(tmp)], check=True)
        body = {"contents": [{"parts": [
            {"inline_data": {"mime_type": "audio/mp3", "data": base64.b64encode(tmp.read_bytes()).decode()}},
            {"text": "Bu müzik parçasında şarkı söyleyen bir insan sesi ve anlaşılır kelimeler (hangi dilde olursa "
                     "olsun: Türkçe, Arapça, Latince…) var mı? Sözsüz mırıltı / 'aaa' vokalizi kelime sayılmaz. "
                     'Sadece JSON: {"sozlu": true|false, "ornek": "duyduğun kelimeler"}'}]}],
                "generationConfig": {"responseMimeType": "application/json"}}
        r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",
                          params={"key": secrets()["GEMINI_API_KEY"]}, json=body, timeout=180).json()
        j = json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
        j = j[0] if isinstance(j, list) else j
        cache[key] = bool(j.get("sozlu"))
        from config import save_json
        save_json(SOZ_KONTROL, cache)
        return cache[key]
    except Exception:  # noqa: BLE001  the library itself is already lyric-free
        return False


def best_start(m, mood="huzun", need=75, avoid=()):
    """Start point from the song's analysed sections (tools/muzik_ekle.py): a wordless part whose
    character fits the episode's mood, with enough music after it; not the start used last time."""
    length = m.get("length") or 0
    room = lambda x: not length or length - float(x.get("bas", 0)) >= min(need, length * 0.5)  # noqa: E731
    allsec = [x for x in m.get("sections") or [] if room(x)]
    secs = [x for x in allsec if x.get("tur") in BED_TYPES]
    if len(secs) < 2:  # mostly sung songs (Saad Bagdade): the chorus is the next best bed
        secs += [x for x in allsec if x.get("tur") == "nakarat"]
    if not secs:
        return float(random.choice(m["starts"])) if m.get("starts") else None
    words = MOOD_WORDS.get(mood, ())
    fit = [x for x in secs if any(w in (x.get("not", "") + " " + x.get("tur", "")).lower() for w in words)]
    fit = fit if len(fit) >= 2 else secs   # one matching part only: keep variety across all fitting parts
    fresh = [x for x in fit if float(x["bas"]) not in set(avoid)] or fit
    return float(random.choice(fresh)["bas"])


def recent_starts(audio_id, n=6):
    hist = load_json(DATA / "history.json", [])[-n:]
    return [float(h["music_start"]) for h in hist
            if h.get("music_id") == audio_id and h.get("music_start") is not None]


def section_at(m, t):
    for x in m.get("sections") or []:
        if float(x.get("bas", 0)) <= t < float(x.get("bit", 1e9)):
            return x
    return None


def duration(path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def mix(voice_video: Path, music: dict, out: Path, sfx=None):
    """Lay the track under the narration: start a little into the track, loop if short,
    fade in/out, keep it ~16 dB under the voice, then limit."""
    src = track_file(music)
    vid_len = duration(voice_video)
    trk_len = duration(src)
    start = music.get("start", 12.0)
    start = min(start, max(0.0, trk_len - vid_len - 1)) if trk_len > vid_len + 5 else 0.0
    fade_out = max(0.0, vid_len - 2.5)
    bed = BED_LUFS - (2 if music.get("priority") else 0) - (2 if music.get("ilahi") else 0)  # sung ilahis lower still: words must not fight the narration
    fc = (f"[1:a]atrim=0:{vid_len:.2f},asetpts=PTS-STARTPTS,"
          f"loudnorm=I={bed}:TP=-6:LRA=7,afade=t=in:d=1.5,afade=t=out:st={fade_out:.2f}:d=2.5"
          + "".join(f",volume='if(between(t,{a:.2f},{b:.2f}),0.04,1)':eval=frame" for a, b in music.get("sus", []))
          + f"[bed];"   # "sus": [(from, to)] the music holds its breath before a turning point (23 Dec 2026)
          f"[0:a][bed]amix=inputs=2:duration=first:normalize=0[vm]")
    from media import sfx as _sfx   # headline swoosh, climax drum hit, soft ambience (10 Dec 2026)
    xin, xch, xlab = _sfx.filter_parts(sfx, 2, vid_len)
    fc += ";" + ";".join(xch) + ";" if xch else ";"
    fc += f"[vm]{''.join(xlab)}amix=inputs={1 + len(xlab)}:duration=first:normalize=0,alimiter=limit=0.89[a]"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(voice_video),
                    "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", str(src), *xin, "-filter_complex", fc,
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-shortest", "-movflags", "+faststart", str(out)], check=True)
    return out
