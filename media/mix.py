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
BED_LUFS = -30        # rivals: music ~15 dB under the voice (voice ends up ~-16 LUFS)


def library():
    return [m for m in load_json(EMBED, []) if m.get("approved") is not False]


def track_file(m) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{m['audio_id']}.mp3"
    if not f.exists():
        subprocess.run(["gh", "release", "download", TAG, "-p", f.name, "-D", str(CACHE), "--clobber"],
                       cwd=ROOT, check=True, capture_output=True)
    return f


def pick(mood="huzun", exclude=(), recent=()):
    lib = [m for m in library() if m["audio_id"] not in set(exclude) | set(recent)] or \
          [m for m in library() if m["audio_id"] not in set(exclude)] or library()
    same = [m for m in lib if m.get("mood") == mood] or lib
    return random.choice(same) if same else None


def duration(path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def mix(voice_video: Path, music: dict, out: Path):
    """Lay the track under the narration: start a little into the track, loop if short,
    fade in/out, keep it ~16 dB under the voice, then limit."""
    src = track_file(music)
    vid_len = duration(voice_video)
    trk_len = duration(src)
    start = min(music.get("start", 12.0), max(0.0, trk_len - vid_len - 1)) if trk_len > vid_len + 5 else 0.0
    fade_out = max(0.0, vid_len - 2.5)
    fc = (f"[1:a]atrim=0:{vid_len:.2f},asetpts=PTS-STARTPTS,"
          f"loudnorm=I={BED_LUFS}:TP=-6:LRA=7,afade=t=in:d=1.5,afade=t=out:st={fade_out:.2f}:d=2.5[bed];"
          f"[0:a][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[a]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(voice_video),
                    "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", str(src), "-filter_complex", fc,
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-shortest", "-movflags", "+faststart", str(out)], check=True)
    return out
