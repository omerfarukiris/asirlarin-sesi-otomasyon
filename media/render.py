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
XF = 0.45  # crossfade seconds
FONT_PATH = next((f for f in ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
                                 "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                                 "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf")
                  if Path(f).exists()), "DejaVuSerif-Bold.ttf")
GOLD, WHITE, INK = (242, 193, 78), (255, 255, 255), (15, 10, 5)
SUB_Y = 1180          # subtitle band top (safe area above IG UI)
rng = np.random.default_rng(11)


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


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
    e = ease(t)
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
GRAIN = [rng.normal(0, 3.0, (H, W, 1)).astype(np.float32) for _ in range(6)]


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
        brk = (len(cur) >= max_words or w["w"][-1:] in ".,!?;:…" or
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


def render_sub(words, active):
    im = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lines = _wrap(words, 900)
    y = 400 - len(lines) * 88 - 20
    for ln in lines:
        txt = " ".join(words[i] for i in ln)
        x = (W - FONT.getlength(txt)) / 2
        for i in ln:
            d.text((x, y), words[i], font=FONT, fill=GOLD if i == active else WHITE, stroke_width=6, stroke_fill=INK)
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


def end_card():
    im = Image.new("RGBA", (W, 200), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    t = "Asırların Sesi"
    d.text(((W - FONT_T.getlength(t)) / 2, 40), t, font=FONT_T, fill=WHITE, stroke_width=4, stroke_fill=INK)
    s = "takip et • devamı geliyor"
    d.text(((W - FONT_B.getlength(s)) / 2, 115), s, font=FONT_B, fill=GOLD, stroke_width=3, stroke_fill=INK)
    return np.asarray(im, np.float32)


def over(base, rgba, y, alpha=1.0):
    h = rgba.shape[0]
    a = rgba[..., 3:4] / 255 * alpha
    base[y:y + h] = base[y:y + h] * (1 - a) + rgba[..., :3] * a
    return base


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


class Scene:
    def __init__(self, sc, base: Path):
        self.start, self.end = sc["start"], sc["end"]
        self.motion, self.focus = sc.get("motion", "drift"), sc.get("focus", [0.5, 0.5])
        self.img = Image.open(base / sc["image"]).convert("RGB")
        self.veo = None
        if sc.get("veo") and (base / sc["veo"]).exists():
            self.veo, self.speed = read_veo(base / sc["veo"])
        self.fx = SceneFX(sc.get("fx"), sc.get("lights"))

    def frame(self, t):
        if self.veo:
            vt = 0.2 + (t - self.start) * self.speed
            i = int(vt * FPS)
            if i < len(self.veo):
                return self.veo[i].astype(np.float32)
            # clip ran out: hold on still with gentle motion
        lt = (t - self.start + XF) / (self.end - self.start + 2 * XF)
        return self.fx.apply(camera(self.img, lt, self.motion, self.focus), t)


def render(sb_path, out_path):
    sb_path = Path(sb_path)
    sb = json.loads(sb_path.read_text())
    base = sb_path.parent
    off, tail = sb.get("offset", 0.4), sb.get("tail", 1.4)
    words = sb["words"]
    total = off + words[-1]["e"] + tail
    scenes = [Scene(s, base) for s in sb["scenes"]]
    scenes[-1].end = max(scenes[-1].end, total)

    subs = []
    for ph in phrases(words):
        toks = [w["w"] for w in ph]
        imgs = [render_sub(toks, k) for k in range(len(toks))]
        starts = [w["s"] + off for w in ph]
        subs.append((ph[0]["s"] + off, ph[-1]["e"] + off, starts, imgs))
    card = text_card(sb.get("title", ""), sb.get("badge", ""))
    endc = end_card()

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
    for n in range(n_frames):
        t = n / FPS
        idx = next((i for i, s in enumerate(scenes) if t < s.end), len(scenes) - 1)
        fr = scenes[idx].frame(t)
        if idx + 1 < len(scenes) and t > scenes[idx].end - XF:
            k = ease((t - (scenes[idx].end - XF)) / XF)
            fr = fr * (1 - k) + scenes[idx + 1].frame(t) * k
        fr = fr * VIG + GRAIN[n % 6]
        fr *= min(1.0, t / 0.5) * min(1.0, (total - t) / 0.8)
        if t < 3.2:
            fr = over(fr, card, 230, min(1, t / 0.4) * min(1, (3.2 - t) / 0.4))
        if t > total - 2.0:
            fr = over(fr, endc, 520, min(1, (t - (total - 2.0)) / 0.4))
        for s, e, starts, imgs in subs:
            if s - 0.1 <= t <= e + 0.2:
                k = max(0, sum(1 for st in starts if st <= t) - 1)
                a = min(1, (t - s + 0.1) / 0.15) * min(1, (e + 0.2 - t) / 0.2)
                fr = over(fr, imgs[k], SUB_Y, a)
        enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg encode failed")
    return {"duration": round(total, 2), "frames": n_frames}


if __name__ == "__main__":
    print(render(sys.argv[1], sys.argv[2]))
