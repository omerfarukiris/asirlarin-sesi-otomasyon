"""Render a storyboard JSON into a 1080x1920 Reel (motion stills + optional Veo clips + karaoke subtitles).

storyboard = {
  "title": "ENDÜLÜS'ÜN SON GÜNÜ", "badge": "BÖLÜM 1/3",
  "audio": "voice.mp3", "offset": 0.4, "tail": 1.4,
  "words": [{"w": "Gırnata'nın", "s": 0.12, "e": 0.6}, ...],          # narration time
  "scenes": [{"image": "s1.png", "veo": null, "start": 0.0, "end": 5.9,
              "motion": "push_in", "focus": [0.6, 0.45], "fx": ["embers"], "lights": [[0.5,0.4]]}, ...]
}
Scene start/end are in video time. Usage: python -m media.render storyboard.json out.mp4
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
XF = 0.45  # half-length of a scene transition (9 Dec 2026, owner: "bir anda her şey değişiyor" -> soft ~0.9 s dissolves)
FONT_PATH = next((f for f in ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
                                 "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                                 "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf")
                  if Path(f).exists()), "DejaVuSerif-Bold.ttf")
HEAD_FONT_PATH = next((f for f in ("/System/Library/Fonts/Supplemental/Arial Black.ttf",
                                      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
                       if Path(f).exists()), FONT_PATH)
GOLD, WHITE, INK = (242, 193, 78), (255, 255, 255), (15, 10, 5)
RED = (228, 52, 44)
SUB_Y = 1180          # subtitle band top (safe area above IG UI)
rng = np.random.default_rng(11)


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def glide(x):
    """Camera travel over a shot: almost constant speed, so it never stops before a cut (23 Dec 2026)."""
    x = min(max(x, 0.0), 1.0)
    return 0.8 * x + 0.2 * ease(x)


# ---------------- camera ----------------
MOTIONS = {
    "push_in": (1.00, 1.16, 0.0, 0.0),
    "pull_out": (1.18, 1.02, 0.0, 0.0),
    "pan_left": (1.12, 1.12, 0.06, 0.0),
    "pan_right": (1.12, 1.12, -0.06, 0.0),
    "rise": (1.10, 1.14, 0.0, 0.05),
    "drift": (1.04, 1.10, 0.02, 0.01),
    # close-ups: a second shot from the same painting (no extra image cost)
    "close_in": (1.30, 1.48, 0.0, 0.0),
    "close_left": (1.42, 1.42, 0.05, 0.0),
    "close_right": (1.42, 1.42, -0.05, 0.0),
    "close_rise": (1.38, 1.44, 0.0, 0.04),
    "handheld": (1.14, 1.20, 0.0, 0.0),
}


def camera(img, t, motion, focus):
    z0, z1, dx, dy = MOTIONS.get(motion, MOTIONS["drift"])
    e = glide(t)
    z = z0 + (z1 - z0) * e
    iw, ih = img.size
    fx, fy = focus
    cx = (0.5 + (fx - 0.5) * e * 0.6 + dx * (e - 0.5) * 2) * iw
    cy = (0.5 + (fy - 0.5) * e * 0.6 + dy * (e - 0.5) * 2) * ih
    if motion == "handheld":  # gentle camera-in-hand sway
        cx += (0.007 * np.sin(t * 19.0) + 0.004 * np.sin(t * 31.0)) * iw
        cy += (0.005 * np.sin(t * 23.0) + 0.003 * np.sin(t * 13.0)) * ih
    if motion.startswith("close"):  # close shots: aim at the focus point from the start
        cx = (fx + dx * (e - 0.5) * 2) * iw
        cy = (fy + dy * (e - 0.5) * 2) * ih
    cw = iw / z
    ch = cw * H / W
    if ch > ih:
        ch = ih / 1.0
        cw = ch * W / H
    x0 = min(max(cx - cw / 2, 0), iw - cw)
    y0 = min(max(cy - ch / 2, 0), ih - ch)
    out = img.transform((W, H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC)
    return np.asarray(out, dtype=np.float32)


# ---------------- effects ----------------
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
_r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
VIG = (1 - 0.42 * np.clip(_r - 0.55, 0, 1) ** 1.6)[..., None]
GRAIN = [rng.normal(0, 1.2, (H, W, 1)).astype(np.float32) for _ in range(6)]


class Particles:
    def __init__(self, n, color, up, size, drift=0.15):
        self.p = rng.random((n, 2)) * [W / 2, H / 2]
        self.v = np.c_[rng.normal(drift, 0.25, n), -rng.uniform(*up, n)]
        self.s = rng.uniform(*size, n)
        self.ph = rng.random(n) * 6.28
        self.color = color

    def layer(self, t):
        im = Image.new("RGB", (W // 2, H // 2))
        d = ImageDraw.Draw(im)
        self.p += self.v
        self.p[:, 0] += np.sin(t * 1.3 + self.ph) * 0.35
        self.p %= [W / 2, H / 2]
        for (x, y), s, ph in zip(self.p, self.s, self.ph):
            a = 0.55 + 0.45 * math.sin(t * 3 + ph)
            d.ellipse((x - s, y - s, x + s, y + s), fill=tuple(int(c * a) for c in self.color))
        im = im.filter(ImageFilter.GaussianBlur(1.6)).resize((W, H), Image.BILINEAR)
        return np.asarray(im, dtype=np.float32)


class Arrows:
    """A volley of arrows (20 Dec 2026, owner: "ok yağıyor dediğinde yukarıdan ok gelsin; fena değil ama daha
    çok"). Two overlapping waves of 28-40 arrows come in from above the frame on a steep diagonal, each with its
    own seeded delay, lane, speed (±20 %) and size (nearer ones bigger), fall all the way into the scene and
    fade where they land. rossark-motion-skill: one clock, no per-frame randomness, linear fall, a short streak."""

    def __init__(self, seed=3, every=2.2):
        r = np.random.default_rng(seed)
        self.n = int(r.integers(28, 41))
        self.x0 = r.uniform(-0.05, 1.35, self.n) * W
        self.delay = r.uniform(0, every, self.n)
        self.speed = r.uniform(0.8, 1.2, self.n) * H * 1.15          # px per second
        self.size = r.uniform(0.7, 1.5, self.n)                      # nearer arrows are bigger
        self.land = r.uniform(0.55, 0.95, self.n) * H               # where each one comes down
        self.every = every
        a = math.radians(r.uniform(58, 66))
        self.dx, self.dy = -math.cos(a), math.sin(a)

    def layer(self, t):
        q = 2
        im = Image.new("RGBA", (W // q, H // q), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        dx, dy = self.dx, self.dy
        for x0, de, sp, sz, land in zip(self.x0, self.delay, self.speed, self.size, self.land):
            if t < de:
                continue
            age = (t - de) % self.every
            dist = age * sp
            hx, hy = (x0 + dx * dist) / q, (-120 + dy * dist) / q
            if hy * q > land + 40:
                continue
            a = min(1.0, age / 0.12) * min(1.0, max(0.0, (land + 40 - hy * q) / 120))
            ln = 70 * sz / q
            tx, ty = hx - dx * ln, hy - dy * ln
            wdt = max(2, int(round(2.6 * sz)))
            ink = (30, 22, 16, int(240 * a))
            d.line([(tx - dx * ln * 0.9, ty - dy * ln * 0.9), (hx, hy)], fill=(45, 35, 28, int(55 * a)), width=wdt + 2)
            d.line([(tx, ty), (hx, hy)], fill=ink, width=wdt)
            hs = 9 * sz
            d.polygon([(hx + dx * hs, hy + dy * hs), (hx - dy * hs * 0.45, hy + dx * hs * 0.45),
                       (hx + dy * hs * 0.45, hy - dx * hs * 0.45)], fill=ink)
            for k in (0.0, 0.12):
                fx, fy = tx + dx * ln * k, ty + dy * ln * k
                f = 10 * sz
                d.line([(fx, fy), (fx - dx * f - dy * f * 0.7, fy - dy * f + dx * f * 0.7)], fill=ink, width=wdt)
                d.line([(fx, fy), (fx - dx * f + dy * f * 0.7, fy - dy * f - dx * f * 0.7)], fill=ink, width=wdt)
        im = im.filter(ImageFilter.GaussianBlur(0.6)).resize((W, H), Image.BILINEAR)
        return np.asarray(im, dtype=np.float32)


def _mist_texture():
    n = rng.random((60, 70)).astype(np.float32)
    im = Image.fromarray((n * 255).astype(np.uint8)).resize((W * 2, H), Image.BICUBIC)
    im = im.filter(ImageFilter.GaussianBlur(40))
    a = np.asarray(im, np.float32) / 255
    band = np.clip(1 - np.abs(np.linspace(-1, 1, H) - 0.25) * 1.6, 0, 1)[:, None]  # lower-middle band
    return (np.clip(a - 0.35, 0, 1) * 1.8 * band)[..., None]


MIST = None


def glow(cx, cy, rx, ry, color):
    g = np.exp(-(((xx - cx) ** 2) / (2 * rx ** 2) + ((yy - cy) ** 2) / (2 * ry ** 2)))[..., None]
    return g * np.array(color, np.float32)


def screen(base, layer, k=1.0):
    return 255 - (255 - base) * (255 - np.clip(layer * k, 0, 255)) / 255


class SceneFX:
    def __init__(self, fx, lights):
        self.fx = set(fx or [])
        self.parts = []
        if "embers" in self.fx:
            self.parts.append((Particles(90, (255, 170, 70), (0.4, 1.3), (1.2, 3.2)), 0.8))
        if "dust" in self.fx:
            self.parts.append((Particles(60, (255, 225, 170), (0.05, 0.35), (0.8, 2.2)), 0.7))
        if "snow" in self.fx:
            self.parts.append((Particles(120, (235, 240, 255), (-1.2, -0.5), (1.0, 2.6), 0.3), 0.8))
        if "rain" in self.fx:
            self.parts.append((Particles(160, (180, 190, 210), (-4.0, -3.0), (0.6, 1.2), 0.6), 0.5))
        self.arrows = Arrows(seed=len(self.fx) * 7 + 3) if "arrows" in self.fx else None
        self.candles = [glow(x * W, y * H, 140, 140, (255, 150, 50)) for x, y in (lights or [])] if "candle" in self.fx else []
        self.columns = [glow(x * W, y * H, 90, 520, (255, 236, 190)) for x, y in (lights or [])] if "light_column" in self.fx else []
        self.amber = [glow(x * W, y * H, 70, 200, (255, 190, 110)) for x, y in (lights or [])] if "amber_light" in self.fx else []

    def apply(self, f, t):
        global MIST
        fl = 0.5 + 0.5 * math.sin(t * 9.1) * math.sin(t * 3.7 + 1)
        if self.candles:
            f = f * (0.97 + 0.05 * fl)
            for g in self.candles:
                f = f + g * (0.18 + 0.12 * fl)
        pulse = 0.75 + 0.25 * math.sin(t * 2.2)
        for g in self.columns:
            f = screen(f, g, 0.85 * pulse)
        for g in self.amber:
            f = screen(f, g, 0.7 * pulse)
        if "mist" in self.fx:
            if MIST is None:
                MIST = _mist_texture()
            off = int((t * 25) % W)
            f = f * (1 - MIST[:, off:off + W] * 0.5) + MIST[:, off:off + W] * 0.5 * 225
        for p, k in self.parts:
            f = screen(f, p.layer(t), k)
        if self.arrows is not None:
            a = self.arrows.layer(t)
            al = a[..., 3:4] / 255
            f = f * (1 - al) + a[..., :3] * al
        return f


# ---------------- text ----------------
FONT = ImageFont.truetype(FONT_PATH, 66)
FONT_T = ImageFont.truetype(FONT_PATH, 46)
FONT_B = ImageFont.truetype(FONT_PATH, 34)


def phrases(words, max_words=5, gap=0.35):
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        brk = (len(cur) >= max_words or w["w"].rstrip('"”’»')[-1:] in ".,!?;:…" or
               (nxt and nxt["s"] - w["e"] > gap) or nxt is None)
        if brk:
            out.append(cur)
            cur = []
    return out


def _wrap(words, maxw):
    lines, cur = [], []
    for i, _ in enumerate(words):
        test = " ".join(words[j] for j in cur + [i])
        if cur and FONT.getlength(test) > maxw:
            lines.append(cur)
            cur = [i]
        else:
            cur.append(i)
    lines.append(cur)
    return lines


KARAOKE = (255, 214, 10)


def render_sub(words, keys=(), cur=None):
    """One phrase, white; the emphasis editor's key words in gold. With `cur` (karaoke, sb["karaoke"]) the word
    being spoken is yellow."""
    im = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lines = _wrap(words, 900)
    y = 400 - len(lines) * 88 - 20
    for ln in lines:
        txt = " ".join(words[i] for i in ln)
        x = (W - FONT.getlength(txt)) / 2
        for i in ln:
            col = KARAOKE if i == cur else GOLD if i in keys else WHITE
            d.text((x, y), words[i], font=FONT, fill=col, stroke_width=6, stroke_fill=INK)
            x += FONT.getlength(words[i] + " ")
        y += 88
    return np.asarray(im, np.float32)


def text_card(title, badge):
    im = Image.new("RGBA", (W, 220), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = 30
    if badge:
        bw = FONT_B.getlength(badge) + 40
        d.rounded_rectangle(((W - bw) / 2, y, (W + bw) / 2, y + 54), 27, fill=(20, 14, 8, 190), outline=GOLD, width=2)
        d.text(((W - FONT_B.getlength(badge)) / 2, y + 9), badge, font=FONT_B, fill=GOLD)
        y += 80
    if title:
        d.text(((W - FONT_T.getlength(title)) / 2, y), title, font=FONT_T, fill=GOLD, stroke_width=4, stroke_fill=INK)
        d.line((W / 2 - 160, y + 70, W / 2 + 160, y + 70), fill=GOLD, width=3)
    return np.asarray(im, np.float32)


FONT_H = ImageFont.truetype(HEAD_FONT_PATH, 74)
FONT_TAG = ImageFont.truetype(HEAD_FONT_PATH, 26)


def _fit(text, font, maxw):
    f = font
    size = font.size
    while f.getlength(text) > maxw and size > 40:
        size -= 4
        f = ImageFont.truetype(HEAD_FONT_PATH, size)
    return f


def headline_img(top, bottom, accent):
    """Two-line kinetic headline like the rivals' ('UHUD'DA' / 'ARKADAN VURDU')."""
    im = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = 10
    for txt, col in ((top, WHITE), (bottom, accent)):
        if not txt:
            continue
        f = _fit(txt, FONT_H, 960)
        d.text(((W - f.getlength(txt)) / 2, y), txt, font=f, fill=col, stroke_width=7, stroke_fill=INK)
        y += f.size + 22
    return np.asarray(im, np.float32)


def tag_img(text):
    im = Image.new("RGBA", (W, 60), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((48, 14), text, font=FONT_TAG, fill=GOLD, stroke_width=3, stroke_fill=INK)
    return np.asarray(im, np.float32)


def end_card(note=""):
    im = Image.new("RGBA", (W, 200), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    t = "Asırların Sesi"
    d.text(((W - FONT_T.getlength(t)) / 2, 40), t, font=FONT_T, fill=WHITE, stroke_width=4, stroke_fill=INK)
    s = note or "takip et • yeni hikâyeler her gün"
    d.text(((W - FONT_B.getlength(s)) / 2, 115), s, font=FONT_B, fill=GOLD, stroke_width=3, stroke_fill=INK)
    return np.asarray(im, np.float32)


def alt_satir(ilk, ikisi):
    """The two-line headline without its first line."""
    dolu = np.where(ilk[..., 3].max(1) > 0)[0]
    out = ikisi.copy()
    if len(dolu):
        out[:int(dolu.max()) + 1] = 0
    return out


def over(base, rgba, y, alpha=1.0):
    h = rgba.shape[0]
    a = rgba[..., 3:4] / 255 * alpha
    base[y:y + h] = base[y:y + h] * (1 - a) + rgba[..., :3] * a
    return base


# ---------------- transitions ----------------
TRANS = ("dissolve",)   # 9 Dec 2026: calm cuts only (flash/punch felt abrupt)
SHOT = 5.5                     # target length of one shot inside a long scene (9 Dec 2026: was 3.1, too busy)
SHOT_CYCLE = ("close_in", "pan_left", "close_rise", "push_in", "close_right", "pan_right")


def _zoom(fr, z):
    """Center zoom of a frame (punch-in)."""
    if z <= 1.001:
        return fr
    im = Image.fromarray(np.clip(fr, 0, 255).astype(np.uint8))
    cw, ch = W / z, H / z
    x0, y0 = (W - cw) / 2, (H - ch) / 2
    return np.asarray(im.transform((W, H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BILINEAR), np.float32)


def _whip(fr, shift, blur=6):
    out = np.zeros_like(fr)
    for k in range(blur):  # motion blur: average of shifted copies
        out += np.roll(fr, int(shift + k * shift / (blur * 2)), axis=1)
    return out / blur


def transition(kind, a, b, k):
    """k: 0 -> 1 across the cut (0.5 = the cut)."""
    if kind == "flash":
        base = a if k < 0.5 else b
        w = max(0.0, 1 - abs(k - 0.5) * 2) ** 1.5
        return screen(base, np.full_like(base, 255.0), 0.75 * w)
    if kind == "punch":
        if k < 0.5:
            return _zoom(a, 1 + 0.10 * (k * 2) ** 2)
        return _zoom(b, 1 + 0.14 * (1 - (k - 0.5) * 2) ** 2)
    if kind in ("whip_l", "whip_r"):
        sgn = -1 if kind == "whip_l" else 1
        if k < 0.5:
            return _whip(a, sgn * W * 0.5 * (k * 2) ** 2)
        return _whip(b, -sgn * W * 0.5 * (1 - (k - 0.5) * 2) ** 2)
    return a * (1 - k) + b * k


# ---------------- sources ----------------
def read_veo(path, speed=0.92):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-vf",
                          f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},unsharp=5:5:0.6,fps={FPS}",
                          "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    frames = []
    while True:
        b = p.stdout.read(W * H * 3)
        if len(b) < W * H * 3:
            break
        frames.append(np.frombuffer(b, np.uint8).reshape(H, W, 3))
    p.wait()
    return frames, speed


class ClipReader:
    """A code-drawn scene clip (map / number card, media/kod_sahne.py), read frame by frame as the render
    moves forward (memory stays small); before its start it shows frame 0, after its end it holds the last."""

    def __init__(self, path):
        self.path, self.p, self.i, self.cur = path, None, -1, None

    def _next(self):
        if self.p is None:
            self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(self.path), "-vf",
                                       f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}",
                                       "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)  # closed early when the scene ends: no noise
        b = self.p.stdout.read(W * H * 3)
        if len(b) < W * H * 3:
            return False
        self.cur = np.frombuffer(b, np.uint8).reshape(H, W, 3).astype(np.float32)
        self.i += 1
        return True

    def frame(self, k):
        while self.i < max(0, k) and self._next():
            pass
        if self.cur is None and not self._next():
            raise RuntimeError(f"clip unreadable: {self.path}")
        return self.cur


def sharp_upscale(im):
    """The budget model draws 768x1376; the video is 1080x1920 and the camera zooms in up to ~1.3x.
    Upscale to ~1.4x the frame with Lanczos and a light unsharp mask, so close-ups stay crisp (free)."""
    target = int(W * 1.4)
    if im.width >= target:
        return im
    h = round(im.height * target / im.width)
    big = im.resize((target, h), Image.LANCZOS)
    return big.filter(ImageFilter.UnsharpMask(radius=2.2, percent=85, threshold=2))


class Scene:
    def __init__(self, sc, base: Path):
        self.start, self.end = sc["start"], sc["end"]
        self.motion, self.focus = sc.get("motion", "drift"), sc.get("focus", [0.5, 0.5])
        self.img = sharp_upscale(Image.open(base / sc["image"]).convert("RGB"))
        self.veo = None
        if sc.get("veo") and (base / sc["veo"]).exists():
            self.veo, self.speed = read_veo(base / sc["veo"])
        self.clip = ClipReader(base / sc["clip"]) if sc.get("clip") and (base / sc["clip"]).exists() else None
        self.fx = SceneFX(sc.get("fx"), sc.get("lights"))
        self.seed = sum(map(ord, sc["image"])) % 4
        self.canli_ic = None
        if sc.get("canlandir") and not self.clip:   # cloth, fire, clouds move inside the painting (23 Dec 2026)
            from media.canlandir import Canlandir
            self.canli_ic = Canlandir(self.img, sc["canlandir"])

    def frame(self, t):
        if self.clip:  # code-drawn map / number card: real time, no camera moves or particles on top
            return self.clip.frame(int((t - self.start) * FPS))
        if self.veo:
            vt = 0.2 + (t - self.start) * self.speed
            i = int(vt * FPS)
            if i < len(self.veo):
                return self.veo[i].astype(np.float32)
            # clip ran out: hold on still with gentle motion
        # one painting = one unbroken camera move (23 Dec 2026, owner: "video kasıyor"): the old hard re-framing
        # every 5.5 s inside a painting, with a small push, looked like the video was stuttering
        dur = self.end - self.start
        lt = (t - self.start + XF) / (dur + 2 * XF)
        resim = self.canli_ic.kare(t - self.start) if self.canli_ic else self.img
        fr = self.fx.apply(camera(resim, lt, self.motion, self.focus), t)
        return fr


def _norm(s):
    return s.replace("I", "ı").replace("İ", "i").lower().strip(".,!?;:'\"“”‘’…()")


def key_indexes(ph, scenes, off):
    """Indexes of the phrase's words that are the emphasis editor's gold words. A multi-word key ("yedi bin")
    lights up only where its words follow each other, so "bin" in "Tarık bin Ziyad" stays white."""
    keys = set()
    norm = [_norm(w["w"]) for w in ph]
    for i, w in enumerate(ph):
        t = w["s"] + off
        for sc in scenes:
            if not (sc["start"] - 0.3 <= t < sc.get("end", 1e9) + 0.3):
                continue
            for v in sc.get("vurgu") or []:
                parts = [p for p in _norm(v).split() if p]
                if not parts or i + len(parts) > len(ph):
                    continue
                if all(len(p) >= 2 and norm[i + k].startswith(p[:5]) for k, p in enumerate(parts)):
                    keys.update(range(i, i + len(parts)))
    return keys


def render(sb_path, out_path):
    sb_path = Path(sb_path)
    sb = json.loads(sb_path.read_text())
    base = sb_path.parent
    off, tail = sb.get("offset", 0.4), sb.get("tail", 1.4)
    words = sb["words"]
    total = off + words[-1]["e"] + tail
    from media import canli   # living paintings: depth movement, birds, light, water, caravan/boat (10 Dec 2026)
    if sb.get("canli") is not None or canli._INSTALLED[0]:
        canli.install(sys.modules[__name__], {"sahne": sb.get("canli")})
    scenes = [Scene(s, base) for s in sb["scenes"]]
    scenes[-1].end = max(scenes[-1].end, total)

    subs = []
    for ph in phrases(words):
        toks = [w["w"] for w in ph]
        keys = key_indexes(ph, sb["scenes"], off)
        imgs = ([render_sub(toks, keys, cur=j) for j in range(len(toks))] if sb.get("karaoke", True)
                else [render_sub(toks, keys)] * len(toks))
        starts = [w["s"] + off for w in ph]
        subs.append((ph[0]["s"] + off, ph[-1]["e"] + off, starts, imgs))
    card = text_card(sb.get("title", ""), sb.get("badge", ""))
    endc = end_card(sb.get("end_note", ""))
    tag = tag_img(("ASIRLARIN SESİ" + (f" · {sb['badge']}" if sb.get("badge") else "")).upper())
    heads = []  # (start, end, time line 2 appears, img line1 only, img both lines)
    for i, sc in enumerate(sb["scenes"]):
        hl = sc.get("headline") or ""
        if not hl:
            continue
        top, _, bottom = hl.partition("|")
        top, bottom = top.strip().upper(), bottom.strip().upper()
        st, en = (sc["start"] + 0.05 if i else 0.25), scenes[i].end - 0.05
        t2 = st + 0.6
        trl = lambda x: x.replace("I", "ı").replace("İ", "i").lower().strip(".,!?'\"")  # noqa: E731 (Turkish I)
        key = trl(bottom.split()[0]) if bottom else ""
        for w in words:  # line 2 pops when the narration reaches its first word
            if st <= w["s"] + off < en and key and trl(w["w"]).startswith(key[:5]):
                t2 = w["s"] + off
                break
        accent = RED if sc.get("accent") == "red" else GOLD
        heads.append((st, en, t2, headline_img(top, "", accent), headline_img(top, bottom, accent)))

    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", str(base / sb["audio"]), "-filter_complex",
         f"[1:a]adelay={int(off * 1000)}:all=1,highpass=f=70,"
         "acompressor=threshold=-20dB:ratio=3:attack=5:release=120,loudnorm=I=-15:TP=-1.5:LRA=9,apad[a]",
         "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-maxrate", "10M", "-bufsize", "20M", "-profile:v", "high", "-level", "4.1",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out_path)],
        stdin=subprocess.PIPE)

    n_frames = int(total * FPS)
    # "kare": [first, last) renders only a piece, to be spliced into a finished video (23 Dec 2026)
    for n in range(*(sb.get("kare") or (0, n_frames))):
        t = n / FPS
        idx = next((i for i, s in enumerate(scenes) if t < s.end), len(scenes) - 1)
        fr = scenes[idx].frame(t)
        cut_prev = idx > 0 and t < scenes[idx].start + XF
        kes = lambda i: 0 < i < len(scenes) and sb["scenes"][i].get("kes")   # noqa: E731  hard cut into scene i
        if idx + 1 < len(scenes) and t > scenes[idx].end - XF and not kes(idx + 1):  # first half of the transition
            kind = TRANS[idx % len(TRANS)]
            k = 0.5 * (t - (scenes[idx].end - XF)) / XF
            fr = transition(kind, fr, scenes[idx + 1].frame(t), k)
        elif cut_prev and not kes(idx):  # second half
            kind = TRANS[(idx - 1) % len(TRANS)]
            k = 0.5 + 0.5 * (t - scenes[idx].start) / XF
            fr = transition(kind, scenes[idx - 1].frame(t), fr, k)
        fr = fr * VIG + GRAIN[n % 6]
        # "giris_hizli": the hook starts at full light, no fade from black (23 Dec 2026)
        fr *= (1.0 if sb.get("giris_hizli") else min(1.0, t / 0.5)) * min(1.0, (total - t) / 0.8)
        if not heads and t < 3.2:
            fr = over(fr, card, 230, min(1, t / 0.4) * min(1, (3.2 - t) / 0.4))
        if tag is not None and t < total - 2.0:
            fr = over(fr, tag, 70, min(1, t / 0.4))
        for hs, he, t2, img1, img2 in heads:
            if hs <= t < he:
                img = img2 if t >= t2 else img1
                a = min(1, (t - hs) / 0.12) * min(1, (he - t) / 0.12)
                pop = t2 if t >= t2 else hs
                if img is img2 and t2 > hs and t - pop < 0.28:   # only the new line pops; the first stays (24 Dec 2026)
                    fr = over(fr, img1, 200, a)
                    img = alt_satir(img1, img2)
                if sb.get("canli_baslik", True) and t - pop < 0.28:  # punchier pop: grows in from 135% with a small bounce
                    k = (t - pop) / 0.28
                    s = 1 + 0.35 * (1 - k) ** 2 - 0.06 * np.sin(np.pi * k)
                    h0, w0 = img.shape[:2]
                    big = np.asarray(Image.fromarray(img.astype(np.uint8), "RGBA").resize(
                        (int(w0 * s), int(h0 * s)), Image.BILINEAR), np.float32)
                    x0 = (big.shape[1] - W) // 2
                    big = big[:, x0:x0 + W] if x0 >= 0 else np.pad(big, ((0, 0), (-x0, W - big.shape[1] + x0), (0, 0)))
                    fr = over(fr, big, 200 - (big.shape[0] - h0) // 2, a * min(1, k * 3))
                    continue
                if t - pop < 0.14:  # pop-in: drop from slightly above
                    y = 200 - int(30 * (1 - (t - pop) / 0.14))
                else:
                    y = 200
                fr = over(fr, img, y, a)
        if t > total - 2.0:
            fr = over(fr, endc, sb.get("kapanis_y", 520), min(1, (t - (total - 2.0)) / 0.4))
        for j, (s, e, starts, imgs) in enumerate(subs):
            son = e + 0.2
            if j + 1 < len(subs):   # gone before the next phrase starts to appear: two phrases never overlap
                son = min(son, max(s + 0.2, subs[j + 1][0] - 0.1))
            if s - 0.1 <= t <= son:
                k = max(0, sum(1 for st in starts if st <= t) - 1)
                a = min(1, (t - s + 0.1) / 0.15) * min(1, (son - t) / 0.08)
                fr = over(fr, imgs[k], SUB_Y, a)
        enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg encode failed")
    return {"duration": round(total, 2), "frames": n_frames}


if __name__ == "__main__":
    print(render(sys.argv[1], sys.argv[2]))
