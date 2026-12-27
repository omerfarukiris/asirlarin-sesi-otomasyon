"""Reel cover (kapak): a clean early frame of the video + big series title + part badge.

Everything important sits inside the middle 1080x1440 band, because the profile grid crops
covers to 3:4. Instagram fetches the cover from a public URL (`cover_url`), see publish/instagram.py.
"""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from media.render import GOLD, HEAD_FONT_PATH, INK, WHITE

W, H = 1080, 1920
SAFE_TOP, SAFE_BOT = 240, 1680


def _tr_ust(s):
    """Turkish capitals: i → İ, ı → I (str.upper() makes ÖMER'IN out of Ömer'in, 17 Dec 2026)."""
    return s.replace("i", "İ").replace("ı", "I").upper()


def _font(size):
    return ImageFont.truetype(HEAD_FONT_PATH, size)


def _wrap(text, size, maxw, max_lines=3):
    """Split into balanced lines, shrinking the font until every line fits."""
    words = text.split()
    while True:
        f = _font(size)
        lines, cur = [], ""
        for w in words:
            t = f"{cur} {w}".strip()
            if f.getlength(t) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        if (len(lines) <= max_lines and all(f.getlength(x) <= maxw for x in lines)) or size <= 60:
            return f, lines
        size -= 6


def _frame(video: Path, at=0.2) -> Image.Image:
    with tempfile.TemporaryDirectory() as t:
        p = Path(t, "f.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={W}:{H}", str(p)], check=True)
        im = Image.open(p).convert("RGB")
        im.load()
    return ImageOps.autocontrast(im, cutoff=1)   # the first frames are still fading in


def _shade(im):
    """Darken top and bottom so the text reads on any image."""
    g = Image.new("L", (1, H))
    for y in range(H):
        top = max(0.0, 1 - y / 520) * 0.75
        bot = max(0.0, (y - 900) / (H - 900)) * 0.85
        g.putpixel((0, y), int(255 * max(top, bot)))
    mask = g.resize((W, H))
    return Image.composite(Image.new("RGB", (W, H), INK), im, mask)


def make_cover(video: Path, out: Path, series_title: str, part=None, parts=None, subtitle="") -> Path:
    im = _frame(video)
    im = ImageEnhance.Color(im).enhance(1.12)
    im = _shade(im)
    d = ImageDraw.Draw(im)

    # title block anchored to the bottom of the safe band
    ft, lines = _wrap(_tr_ust(series_title), 118, 960)
    fs, sub = _wrap(_tr_ust(subtitle), 52, 940, 2) if subtitle else (None, [])
    gap = 14
    block = len(lines) * (ft.size + gap) + (len(sub) * (fs.size + 10) + 30 if sub else 0)
    y = SAFE_BOT - 40 - block

    if part:
        badge = f"{part}. BÖLÜM" + (f" / {parts}" if parts and parts > 1 else "")
        fb = _font(46)
        bw = fb.getlength(badge) + 64
        bx, by = (W - bw) / 2, y - 110
        d.rounded_rectangle((bx, by, bx + bw, by + 80), radius=40, fill=GOLD)
        d.text((bx + 32, by + 12), badge, font=fb, fill=INK)

    for i, ln in enumerate(lines):
        col = WHITE if i < len(lines) - 1 or len(lines) == 1 else GOLD
        d.text(((W - ft.getlength(ln)) / 2, y), ln, font=ft, fill=col, stroke_width=8, stroke_fill=INK)
        y += ft.size + gap
    if sub:
        y += 30
        for ln in sub:
            d.text(((W - fs.getlength(ln)) / 2, y), ln, font=fs, fill=WHITE, stroke_width=5, stroke_fill=INK)
            y += fs.size + 10

    im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=60))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=90)
    return out


HOLD, FADE = 0.35, 0.4     # the cover opens the video, then dissolves into the same picture
COVER_MS = 150             # thumb_offset: Instagram takes this frame as the cover


def devam_karti(out: Path) -> Path:
    """Transparent "continued in part 2" band for the last seconds of part 1."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    metin, f = _tr_ust("Devamı 2. bölümde"), _font(64)
    tw = d.textlength(metin, font=f)
    x, y = (W - tw) / 2, SAFE_TOP + 60
    d.rounded_rectangle((x - 36, y - 22, x + tw + 36, y + 100), 28, fill=(0, 0, 0, 180))
    d.text((x, y), metin, font=f, fill=(255, 214, 110, 255))
    im.save(out)
    return out


def make_for(video: Path, series_title: str, part, parts, subtitle="") -> Path:
    part = part if parts and parts > 1 else None
    return make_cover(video, video.with_name("kapak.jpg"), series_title, part, parts, subtitle)


def stamp(video: Path, cover: Path, out: Path | None = None) -> Path:
    """Put the cover over the first ~0.75 s (hold, then dissolve). In place when `out` is None.
    Upload copies (*_ig0.mp4) keep their 720p bitrate so the Instagram upload stays small."""
    out = out or video
    tmp = out.with_name(out.stem + "_kapakli.mp4")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    w, h = probe.stdout.strip().split(",")[:2]
    enc = (["-crf", "24", "-maxrate", "1200k", "-bufsize", "2400k", "-preset", "slow"]
           if out.name.endswith("_ig0.mp4") and int(w) < 1080 else ["-crf", "17", "-preset", "medium"])
    fc = (f"[1:v]scale={w}:{h},format=rgba,fade=t=out:st={HOLD}:d={FADE}:alpha=1[c];"
          f"[0:v][c]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-loop", "1", "-t", f"{HOLD + FADE + 0.1}",
                    "-i", str(cover), "-filter_complex", fc, "-map", "[v]", "-map", "0:a?", "-c:a", "copy",
                    "-c:v", "libx264", "-profile:v", "high", "-r", "30", *enc, "-movflags", "+faststart",
                    str(tmp)], check=True)
    tmp.replace(out)
    return out
