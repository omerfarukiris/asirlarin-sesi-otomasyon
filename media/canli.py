"""Living paintings (owner, 10 Dec 2026: "B'den devam et"). Costs nothing; only render time.

2. depth parallax - a depth map (Depth Anything V2 Small, Apache-2.0; media/derinlik.py) moves the near parts
   of the painting more than the far ones, so a still picture looks like a slow 3D camera move;
3. small moving things - birds crossing the sky, soft light rays, glints on water;
4. code-drawn silhouettes - a camel caravan walking on the horizon, a felucca sailing on the water
   (rossark-motion-skill rules: one clock, a bob on every step, parts that follow a beat later).

`auto(sb, base, prompts)` decides per scene what to add; render.render() calls `install()` when the
storyboard has a "canli" block. OpenCV does the per-pixel work so a cloud runner keeps up.
"""
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OPTS = {}
_INSTALLED = [False]
_GRID = {}
INK = (40, 30, 22, 255)


def _grid(h, w):
    if (h, w) not in _GRID:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        _GRID[(h, w)] = (yy, xx)
    return _GRID[(h, w)]


# ---------------------------------------------------------------- 2. parallax
def depth_ready(depth_img):
    """Near parts are widened past their own edge and the step is softened (23 Dec 2026, owner: "figürler ikiye
    bölünüyor"): the edge of a figure then lies inside one depth, so the figure moves as one piece and only the
    plain ground around it stretches. Without this the edge of a figure was drawn a second time beside it."""
    d = np.asarray(depth_img.convert("L"), np.uint8)
    r = max(3, int(d.shape[1] * 0.045))
    d = cv2.dilate(d, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return Image.fromarray(cv2.GaussianBlur(d, (0, 0), r * 0.5)).convert("RGB")


def parallax(frame, depth, t, seed=0, amp=15.0, dt=None):
    """A slow 3D camera on a still painting: near parts sway a little more than the far ones and come slightly
    closer over the shot. The largest difference between near and far must stay well under depth_ready's margin
    (~48 px), so no sky drift and a small amp (23 Dec 2026)."""
    h, w = depth.shape
    yy, xx = _grid(h, w)
    ph = seed * 1.7
    dt = t if dt is None else dt
    px = amp * math.sin(2 * math.pi * 0.06 * t + ph)
    py = amp * 0.3 * math.cos(2 * math.pi * 0.045 * t + ph)
    k = depth - 0.35                                   # far stays, near moves
    zoom = 1 + 0.018 * (1 - math.exp(-dt / 6.0)) * np.clip(depth, 0, 1)
    mx = (xx - w / 2) / zoom + w / 2 - px * k
    my = (yy - h / 2) / zoom + h / 2 - py * k
    return cv2.remap(frame, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_CUBIC,
                     borderMode=cv2.BORDER_REFLECT)


# ---------------------------------------------------------------- 3. small moving things
class Birds:
    def __init__(self, seed, w, h):
        r = np.random.default_rng(seed)
        self.n = int(r.integers(4, 8))
        self.base = r.uniform(0, 1, (self.n, 2)) * [0.25 * w, 0.06 * h] + [0, 0.10 * h]
        self.ph = r.uniform(0, 6.28, self.n)
        self.speed = r.uniform(55, 80)
        self.w, self.h = w, h

    def layer(self, t):
        band = Image.new("RGBA", (self.w, int(self.h * 0.3)), (0, 0, 0, 0))
        d = ImageDraw.Draw(band)
        for (bx, by), ph in zip(self.base, self.ph):
            x = (bx + t * self.speed) % (self.w * 1.4) - self.w * 0.2
            y = by + 6 * math.sin(t * 1.3 + ph)
            f = math.sin(t * 9 + ph)                       # wing beat
            d.line([(x - 11, y - 4 * f), (x, y + 2), (x + 11, y - 4 * f)], fill=(35, 28, 22, 200), width=3)
        return np.asarray(band.filter(ImageFilter.GaussianBlur(0.8)), np.float32)


def light_rays(h, w, t):
    q = 4
    yy, xx = _grid(h // q, w // q)
    ang = (xx * 0.8 + yy * 0.35) * q / w
    rays = 0.5 + 0.5 * np.sin(ang * 18 + t * 0.35) * np.sin(ang * 7 - t * 0.21)
    fall = np.clip(1 - yy * q / (h * 0.75), 0, 1) ** 1.5
    small = (rays * fall * 26).astype(np.float32)
    big = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    return big[..., None] * np.array([1.0, 0.92, 0.75], np.float32)


def water_mask(rgb):
    """Teal / turquoise / blue pixels (OpenCV hue 75-115 ~ 150-230 degrees) with some colour: rivers, sea."""
    hsv = cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8), cv2.COLOR_RGB2HSV).astype(np.float32)
    hue, sat = hsv[..., 0], hsv[..., 1]
    return np.clip((sat - 15) / 20, 0, 1) * ((hue > 55) & (hue < 112))


def water_sparkle(fr, t, dep=None):
    """Moving glints on blue-green water (found by colour; the far sky is left out by depth)."""
    h, w = fr.shape[:2]
    q = 2
    sm = cv2.resize(fr, (w // q, h // q), interpolation=cv2.INTER_AREA)
    water = water_mask(sm)
    if dep is not None:
        d = cv2.resize(dep.astype(np.float32), (w // q, h // q), interpolation=cv2.INTER_AREA)
        water = water * np.clip((d - d.min() - 0.05) / 0.08, 0, 1)   # not the sky
    yy, xx = _grid(h // q, w // q)
    wave = np.sin(xx * q * 0.045 + yy * q * 0.11 - t * 2.2) * np.sin(xx * q * 0.017 - yy * q * 0.05 + t * 1.3)
    glint = (np.clip(wave - 0.6, 0, 1) * 2.0 * water * 55).astype(np.float32)
    return fr + cv2.resize(glint, (w, h), interpolation=cv2.INTER_LINEAR)[..., None]


# ---------------------------------------------------------------- 4. code-drawn silhouettes
def camel(d, x, y, t, s=1.0, ph=0.0, rider=True):
    """A walking camel seen from the side, legs in a four-beat walk, body bobbing on each step."""
    step = t * 3.2 + ph
    y = y - 2.5 * s * abs(math.sin(step))
    d.polygon([(x - 34 * s, y - 40 * s), (x - 10 * s, y - 62 * s), (x + 8 * s, y - 58 * s), (x + 24 * s, y - 44 * s),
               (x + 26 * s, y - 30 * s), (x - 34 * s, y - 28 * s)], fill=INK)
    nk = math.sin(step + 0.6) * 3 * s                     # the neck follows a beat later
    d.line([(x + 22 * s, y - 40 * s), (x + 40 * s, y - 58 * s + nk), (x + 48 * s, y - 72 * s + nk)], fill=INK,
           width=max(1, int(8 * s)))
    d.ellipse((x + 42 * s, y - 80 * s + nk, x + 58 * s, y - 68 * s + nk), fill=INK)
    for i, lx in enumerate((-26, -18, 14, 22)):
        a = math.sin(step + i * math.pi / 2) * 0.45
        kx, ky = x + lx * s + math.sin(a) * 10 * s, y - 14 * s
        d.line([(x + lx * s, y - 30 * s), (kx, ky), (kx + math.sin(a) * 8 * s, y + 4 * s)], fill=INK,
               width=max(1, int(5 * s)))
    if rider:
        d.polygon([(x - 14 * s, y - 60 * s), (x + 2 * s, y - 60 * s), (x - 2 * s, y - 92 * s), (x - 10 * s, y - 92 * s)],
                  fill=INK)
        d.ellipse((x - 13 * s, y - 106 * s, x + 1 * s, y - 90 * s), fill=INK)


def felucca(d, t, x, y, s=1.0):
    """A Nile sailboat: hull bobbing on the swell, the mast leaning a beat after the hull rises."""
    y = y + 3 * s * math.sin(t * 1.4)
    tilt = 0.04 * math.sin(t * 1.4 - 0.5)
    d.polygon([(x - 46 * s, y), (x + 50 * s, y), (x + 36 * s, y + 14 * s), (x - 34 * s, y + 14 * s)], fill=INK)
    top = y - 120 * s
    tx = x + math.sin(tilt) * 120 * s
    d.line([(x, y), (tx, top)], fill=INK, width=max(1, int(4 * s)))
    belly = 18 * s * (1 + 0.15 * math.sin(t * 0.9))
    d.polygon([(tx, top), (x + 4 * s, y - 10 * s), (x + 58 * s + belly, y - 18 * s), (tx + 10 * s, top + 8 * s)],
              fill=(240, 228, 205, 255))


def paint_on(img, conf, dt):
    """The painting with this moment's caravan / boat drawn in, in the painting's own coordinates."""
    if not (conf.get("kervan") or conf.get("gemi")):
        return img
    iw, ih = img.size
    out = img.copy()
    for kind in ("kervan", "gemi"):
        if not conf.get(kind):
            continue
        x, y, k, sp = conf[kind]
        s = k * iw / 1000
        top, bot = int(max(0, y * ih - 140 * s)), int(min(ih, y * ih + 30 * s))
        band = Image.new("RGBA", (iw, bot - top), (0, 0, 0, 0))
        d = ImageDraw.Draw(band)
        if kind == "kervan":
            for i in range(3):
                camel(d, x * iw + dt * 14 * s * sp - i * 125 * s, y * ih - top, dt, s, ph=i * 1.1, rider=i % 2 == 0)
        else:
            felucca(d, dt, x * iw + dt * 9 * s * sp, y * ih - top, s)
        band = band.filter(ImageFilter.GaussianBlur(0.6 * iw / 1000))
        region = out.crop((0, top, iw, bot)).convert("RGBA")
        region.alpha_composite(band)
        out.paste(region.convert("RGB"), (0, top))
    return out


# ---------------------------------------------------------------- choosing what goes where
KUM = ("desert", "dune", "sand", "caravan", "çöl", "kum", "kervan", "sefer", "army march", "road")
SU = ("river", "nile", "sea", "ocean", "harbor", "harbour", "ship", "boat", "shore", "lake", "nehir", "deniz",
      "gemi", "golden horn", "bosphorus", "waves")
ICERI = ("interior", "indoors", "inside a", "inside the", "room", "palace hall", "library", "candlelit",
         "at night", "night sky", "moonlit", "lantern")


def _analyse(img_path, depth_path):
    """Sky, horizon, water and far ground of one painting, from its depth map (relative to its own range)."""
    im = np.asarray(Image.open(img_path).convert("RGB").resize((192, 344)), np.float32)
    dp = np.asarray(Image.open(depth_path).convert("L").resize((192, 344)), np.float32) / 255
    d0 = float(np.percentile(dp, 2))
    sky = (dp < d0 + 0.04) & (im.mean(-1) > 140)
    far = dp < d0 + 0.18
    rows = (dp > d0 + 0.06).mean(1)
    horizon = next((i for i in range(344) if rows[i] > 0.5), None)
    hsv = cv2.cvtColor(im.astype(np.uint8), cv2.COLOR_RGB2HSV)
    water = (hsv[..., 0] > 55) & (hsv[..., 0] < 112) & (hsv[..., 1] > 15) & (dp > d0 + 0.05)
    return {"sky_top": float(sky[:60].mean()), "horizon": horizon / 344 if horizon else None,
            "water": water, "far": far, "d0": d0}


def _spot(far, y0, y1):
    """First row in y0..y1 with a long run of far-away ground: (y, left x)."""
    h, w = far.shape
    for yi in range(max(0, int(y0 * h)), min(h, int(y1 * h))):
        xs = np.where(far[yi, int(0.1 * w):int(0.9 * w)])[0]
        if len(xs) > w * 0.25:
            return yi / h, (xs[0] + int(0.1 * w)) / w
    return None


YER_PROMPT = (
    "This is a vertical hand-painted illustration. Find where two small animated silhouettes could be added so "
    "they look like part of the scene:\n"
    "kervan: a tiny line of camels walking on open ground or a dune ridge FAR in the distance (feet on the ground "
    "line; never on a building, wall, rock face, person or in the sky).\n"
    "gemi: a small sailboat floating on open water (river/sea) in the middle or far distance (hull on the water "
    "line; not over other boats, rocks or people).\n"
    "Coordinates are fractions of the image (0..1, x from left, y from top). y = the ground/water line where they "
    "touch. x0..x1 = the free stretch along that line (at least 0.2 wide). boy = how tall a standing person would "
    "look at that spot, as a fraction of image height. Use null when there is no natural place. Only JSON:\n"
    '{"kervan":{"y":0.0,"x0":0.0,"x1":0.0,"boy":0.0} or null,"gemi":{"y":0.0,"x0":0.0,"x1":0.0,"boy":0.0} or null}')


def yerler(img_path, cache):
    """Ask Gemini (flash, a fraction of a cent) where a caravan / boat fits in this painting; cached per image."""
    key = Path(img_path).name
    if key in cache:
        return cache[key]
    import base64
    import io
    import json as _json
    import requests
    from config import secrets
    im = Image.open(img_path).convert("RGB")
    im.thumbnail((512, 912))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": "image/jpeg",
                                                      "data": base64.b64encode(buf.getvalue()).decode()}},
                                     {"text": YER_PROMPT}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
    r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",
                      params={"key": secrets()["GEMINI_API_KEY"]}, json=body, timeout=120).json()
    j = _json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
    j = j[0] if isinstance(j, list) else j
    cache[key] = j
    return j


def _place(spot, kind, iw, ih):
    """Gemini's answer -> [x0, y, size, direction] for paint_on (size: camel/boat height ~ 1.2 people)."""
    if not spot or not all(k in spot for k in ("y", "x0", "x1")) or spot["x1"] - spot["x0"] < 0.15:
        return None
    boy = min(0.06, max(0.012, float(spot.get("boy") or 0.025)))
    px = boy * ih * (1.15 if kind == "kervan" else 1.4)          # wanted height in pixels
    k = px / (106 if kind == "kervan" else 120) * 1000 / iw      # camel+rider ~106 s, boat ~120 s
    return [round(float(spot["x0"]) + 0.03, 3), round(float(spot["y"]), 3), round(k, 3), 1]


def auto(sb, base, prompts, cache=None):
    """{scene index: options} for one storyboard. prompts: {image file: its English image prompt}.
    `cache` (a dict, saved by the caller) keeps Gemini's caravan/boat spots per painting."""
    seen, out, used = {}, {}, set()
    cache = {} if cache is None else cache
    for i, sc in enumerate(sb["scenes"]):
        img = sc.get("image") or ""
        dpath = base / (img.rsplit(".", 1)[0] + "_depth.png")
        if sc.get("clip") or sc.get("veo") or not img or not dpath.exists():
            continue
        if img not in seen:
            seen[img] = _analyse(base / img, dpath)
        a, p = seen[img], (prompts.get(img) or "").lower()
        wide = not str(sc.get("motion", "")).startswith("close")
        inside = any(k in p for k in ICERI)
        c = {}   # water glints ("su") off, 14 Dec 2026: drew a regular dash pattern, even on clothes
        if not inside:
            c["isik"] = 1
            if wide and a["sky_top"] > 0.25:
                c["kus"] = 1
        # one code-drawn moving thing per painting, in its first wide outdoor shot
        if wide and not inside and img not in used and any(k in p for k in SU + KUM):
            try:
                y = yerler(base / img, cache)
                iw, ih = Image.open(base / img).size
                g = _place(y.get("gemi"), "gemi", iw, ih) if any(k in p for k in SU) else None
                kv = None   # caravan off, 14 Dec 2026: in a street scene it walked across a house wall
                if g:
                    c["gemi"] = g
                elif kv:
                    c["kervan"] = kv
                used.add(img)
            except Exception:  # noqa: BLE001  no spot, no silhouette
                used.add(img)
        if c:
            out[i] = c
    return out


# ---------------------------------------------------------------- wiring into render.py
def install(render, opts):
    """Patch render.Scene once; `opts` = {"sahne": {index: options}} for the next render."""
    OPTS.clear()
    OPTS.update(opts)
    OPTS["_n"] = 0
    if _INSTALLED[0]:
        return
    _INSTALLED[0] = True
    orig_init, orig_frame = render.Scene.__init__, render.Scene.frame
    W, H = render.W, render.H

    def init(self, sc, base):
        orig_init(self, sc, base)
        self.idx = OPTS.get("_n", 0)
        OPTS["_n"] = self.idx + 1
        sahne = OPTS.get("sahne") or {}
        self.conf = sahne.get(self.idx) or sahne.get(str(self.idx)) or {}
        self.depth_img = None
        dp = base / (sc["image"].rsplit(".", 1)[0] + "_depth.png") if sc.get("image") else None
        if OPTS.get("sahne") is not None and dp is not None and dp.exists():
            self.depth_img = depth_ready(Image.open(dp).convert("L").resize(self.img.size, Image.BICUBIC))
        self.birds = Birds(self.idx * 31 + 7, W, H) if self.conf.get("kus") else None

    def frame(self, t):
        if self.clip or self.veo or (self.depth_img is None and not self.conf):
            return orig_frame(self, t)
        dt = t - self.start
        painted = self.img
        self.img = paint_on(painted, self.conf, dt)
        real_camera = render.camera
        cams = []

        def cam(img, lt, motion, focus):             # remember the shot so the depth map gets the same one
            cams.append((lt, motion, focus))
            return real_camera(img, lt, motion, focus)
        render.camera = cam
        try:
            fr = orig_frame(self, t)
        finally:
            render.camera = real_camera
            self.img = painted
        dep = None
        if self.depth_img is not None and cams:
            dep = (real_camera(self.depth_img, *cams[0])[..., 0] / 255.0).astype(np.float32)
            fr = parallax(np.ascontiguousarray(fr, np.float32), dep, t, seed=self.idx, dt=dt)
        if self.conf.get("su"):
            fr = water_sparkle(fr, t, dep)
        if self.conf.get("isik"):
            fr = fr + light_rays(H, W, t)
        if self.birds:
            band = self.birds.layer(dt)
            al = band[..., 3:4] / 255 * 0.85
            hb = band.shape[0]
            fr[:hb] = fr[:hb] * (1 - al) + band[..., :3] * al
        return np.clip(fr, 0, 255)

    render.Scene.__init__ = init
    render.Scene.frame = frame
