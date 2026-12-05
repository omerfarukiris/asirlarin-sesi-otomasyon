"""Huzur Notlari animation demo: motion stills + Veo clip + karaoke subtitles -> MP4 (1080x1920, 30fps)."""
import math, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

D = "/Users/omerfarukiris/Claude/shorts/ornekler/animasyon_demo/"
OUT = D + "demo_endulus.mp4"
W, H, FPS = 1080, 1920, 30
OFF = 0.4                      # narration starts at t=0.4
TOTAL = 16.6
rng = np.random.default_rng(7)

# ---------- helpers ----------
def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)

def kenburns(img, t, z0, z1, c0, c1):
    iw, ih = img.size
    e = ease(t)
    z = z0 + (z1 - z0) * e
    cx = (c0[0] + (c1[0] - c0[0]) * e) * iw
    cy = (c0[1] + (c1[1] - c0[1]) * e) * ih
    cw = iw / z
    ch = cw * H / W
    if ch > ih:
        ch = ih; cw = ch * W / H
    x0 = min(max(cx - cw / 2, 0), iw - cw)
    y0 = min(max(cy - ch / 2, 0), ih - ch)
    return np.asarray(img.transform((W, H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC), dtype=np.float32)

# vignette + grain
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
VIG = (1 - 0.42 * np.clip(r - 0.55, 0, 1) ** 1.6)[..., None]
GRAIN = [rng.normal(0, 5.5, (H, W, 1)).astype(np.float32) for _ in range(6)]

# particles (embers / dust) on half-res layer
class Particles:
    def __init__(self, n, color, up, size):
        self.p = rng.random((n, 2)) * [W / 2, H / 2]
        self.v = np.c_[rng.normal(0.15, 0.25, n), -rng.uniform(*up, n)]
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
            c = tuple(int(ch * a) for ch in self.color)
            d.ellipse((x - s, y - s, x + s, y + s), fill=c)
        im = im.filter(ImageFilter.GaussianBlur(1.6)).resize((W, H), Image.BILINEAR)
        return np.asarray(im, dtype=np.float32)

def screen(base, layer, k=1.0):
    return 255 - (255 - base) * (255 - layer * k) / 255

def glow(cx, cy, rad, color):
    g = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * rad ** 2)))[..., None]
    return g * np.array(color, np.float32)

# ---------- subtitles ----------
FONT = ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", 66)
FONT_T = ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", 46)
SEGS = [  # (start, end, text) in narration time
    (0.12, 2.33, "2 Ocak 1492..."),
    (2.92, 5.18, "Gırnata'nın kapıları son kez açıldı."),
    (5.76, 7.39, "Endülüs'ün son sultanı,"),
    (7.70, 9.66, "şehrin anahtarlarını teslim etti."),
    (10.33, 11.65, "Atını tepeye sürdü..."),
    (12.18, 14.84, "dönüp El-Hamra'ya son bir kez baktı."),
]
GOLD, WHITE = (242, 193, 78), (255, 255, 255)

def wrap(words, maxw):
    lines, cur = [], []
    for i, w in enumerate(words):
        test = " ".join(words[j] for j in cur + [i])
        if cur and FONT.getlength(test) > maxw:
            lines.append(cur); cur = [i]
        else:
            cur.append(i)
    lines.append(cur)
    return lines

def render_sub(words, active):
    im = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lines = wrap(words, 900)
    y = 400 - len(lines) * 88 - 20
    for ln in lines:
        txt = " ".join(words[i] for i in ln)
        x = (W - FONT.getlength(txt)) / 2
        for i in ln:
            col = GOLD if i == active else WHITE
            d.text((x, y), words[i], font=FONT, fill=col, stroke_width=6, stroke_fill=(15, 10, 5))
            x += FONT.getlength(words[i] + " ")
        y += 88
    return im

SUBS = []
for s, e, txt in SEGS:
    words = txt.split()
    lens = np.array([len(w) + 1 for w in words], float)
    bounds = s + (e - s) * np.r_[0, np.cumsum(lens) / lens.sum()]
    imgs = [np.asarray(render_sub(words, k), np.float32) for k in range(len(words))]
    SUBS.append((s + OFF, e + OFF, bounds + OFF, imgs))

def title_img():
    im = Image.new("RGBA", (W, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    txt = "ENDÜLÜS'ÜN SON GÜNÜ"
    x = (W - FONT_T.getlength(txt)) / 2
    d.text((x, 40), txt, font=FONT_T, fill=GOLD, stroke_width=4, stroke_fill=(15, 10, 5))
    d.line((W / 2 - 160, 118, W / 2 + 160, 118), fill=GOLD, width=3)
    return np.asarray(im, np.float32)
TITLE = title_img()

def over(base, rgba, y, alpha=1.0):
    h = rgba.shape[0]
    a = rgba[..., 3:4] / 255 * alpha
    base[y:y + h] = base[y:y + h] * (1 - a) + rgba[..., :3] * a
    return base

# ---------- sources ----------
S1 = Image.open(D + "s1_elhamra.jpeg").convert("RGB")
S3 = Image.open(D + "s3_anahtar.jpeg").convert("RGB")
veo = subprocess.Popen(["ffmpeg", "-v", "error", "-i", D + "s2_veo.mp4", "-vf",
                        f"scale={W}:{H}:flags=lanczos,unsharp=5:5:0.6,fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       stdout=subprocess.PIPE)
VEO_FRAMES = []
while True:
    b = veo.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    VEO_FRAMES.append(np.frombuffer(b, np.uint8).reshape(H, W, 3))

EMBERS = Particles(90, (255, 170, 70), (0.4, 1.3), (1.2, 3.2))
DUST = Particles(60, (255, 225, 170), (0.05, 0.35), (0.8, 2.2))
CANDLE_L = glow(0.04 * W, 0.33 * H, 140, (255, 150, 50))
CANDLE_R = glow(0.95 * W, 0.33 * H, 140, (255, 150, 50))
KEYG = glow(0.62 * W, 0.42 * H, 260, (255, 190, 90))

# scene windows
A_END, B_START, B_END, C_START = 6.1, 5.6, 10.6, 10.1

def scene1(t):
    f = kenburns(S1, t / A_END, 1.0, 1.18, (0.5, 0.5), (0.68, 0.46))
    return screen(f, EMBERS.layer(t), 0.8)

def scene2(t):
    lt = (t - B_START) / (B_END - B_START)
    f = kenburns(S3, lt, 1.06, 1.24, (0.52, 0.48), (0.6, 0.44))
    fl = 0.5 + 0.5 * math.sin(t * 9.1) * math.sin(t * 3.7 + 1)
    f = f * (0.97 + 0.05 * fl)
    f = f + (CANDLE_L + CANDLE_R) * (0.18 + 0.12 * fl) + KEYG * (0.06 + 0.04 * fl)
    return screen(f, DUST.layer(t), 0.7)

def scene3(t):
    vt = 0.2 + (t - C_START) * 0.92
    i = min(int(vt * FPS), len(VEO_FRAMES) - 1)
    return VEO_FRAMES[i].astype(np.float32)

enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                        "-i", "-", "-i", D + "anlatim.mp3", "-filter_complex",
                        f"[1:a]adelay={int(OFF*1000)}:all=1,highpass=f=70,acompressor=threshold=-20dB:ratio=3:attack=5:release=120,"
                        f"loudnorm=I=-15:TP=-1.5:LRA=9,apad[a]",
                        "-map", "0:v", "-map", "[a]", "-t", str(TOTAL), "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", OUT],
                       stdin=subprocess.PIPE)

N = int(TOTAL * FPS)
for n in range(N):
    t = n / FPS
    if t < B_START:
        fr = scene1(t)
    elif t < A_END:
        k = ease((t - B_START) / (A_END - B_START)); fr = scene1(t) * (1 - k) + scene2(t) * k
    elif t < C_START:
        fr = scene2(t)
    elif t < B_END:
        k = ease((t - C_START) / (B_END - C_START)); fr = scene2(t) * (1 - k) + scene3(t) * k
    else:
        fr = scene3(t)
    fr = fr * VIG + GRAIN[n % 6]
    # fade in / out
    fr *= min(1.0, t / 0.6) * min(1.0, (TOTAL - t) / 0.9)
    # title hook
    if t < 3.2:
        a = min(1, t / 0.5) * min(1, (3.2 - t) / 0.4)
        fr = over(fr, TITLE, 250, a)
    # karaoke subtitles
    for s, e, bounds, imgs in SUBS:
        if s - 0.1 <= t <= e + 0.25:
            k = int(np.clip(np.searchsorted(bounds, t) - 1, 0, len(imgs) - 1))
            a = min(1, (t - s + 0.1) / 0.15) * min(1, (e + 0.25 - t) / 0.2)
            fr = over(fr, imgs[k], 1180, a)
    enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    if n % 60 == 0:
        print(f"{n}/{N}", file=sys.stderr, flush=True)
enc.stdin.close(); enc.wait()
print("done", OUT)
