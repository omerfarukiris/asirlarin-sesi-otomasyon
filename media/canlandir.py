"""Resmin içini canlandırma (23 Ara 2026, kullanıcı: "biraz animasyon katma ihtimalimiz yok mu?").

Bir resmin seçilen bölgeleri tek saatle, küçük ve yumuşak hareket eder; hiçbir şey ışınlanmaz:
  dalga  kumaş, yele, kuyruk, ot: sabit ucundan uzaklaştıkça büyüyen, boyunca ilerleyen dalga
  ates   alev: yukarı doğru titreyen bükülme ve parlaklık
  akis   bulut, duman, toz: iki fazlı akış (durmadan ilerler, atlama görünmez)
  kay    bir bölge çekim boyunca yavaşça yer değiştirir (uzanan el)
  parla  resimdeki ateş renkli noktalar kendi ritminde titrer (kamp ateşleri, meşaleler)
  zipla  dörtnala gidişin hafif sarsıntısı (bütün kare)
Koordinatlar resmin 0..1 oranı, genlikler 768 px genişlikteki resme göre."""
import math

import cv2
import numpy as np
from PIL import Image


class Canlandir:
    def __init__(self, img, spec):
        self.src = np.asarray(img.convert("RGB"), np.uint8)
        self.H, self.W = self.src.shape[:2]
        self.h, self.w = 672, 384                       # motion is computed small, then enlarged
        self.yy, self.xx = np.mgrid[0:self.h, 0:self.w].astype(np.float32)
        self.u, self.v = self.xx / self.w, self.yy / self.h
        self.spec = [dict(s, m=self._maske(s)) for s in spec]
        k = cv2.resize(self.src, (self.w, self.h), interpolation=cv2.INTER_AREA).astype(np.float32)
        ates = np.clip((k[..., 0] - 150) / 70, 0, 1) * np.clip((k[..., 0] - k[..., 2] - 80) / 60, 0, 1)
        # only small lights flicker: a whole orange wall or sunset sky turned into a marbled pattern (23 Dec 2026)
        ates = ates * np.clip(1.3 - 3.2 * cv2.GaussianBlur(ates, (0, 0), 13), 0, 1)
        self.sicak = cv2.GaussianBlur(cv2.dilate(ates, np.ones((3, 3))), (0, 0), 3.0)
        r = np.random.default_rng(9)
        self.faz = cv2.resize(r.uniform(0, 6.28, (42, 24)).astype(np.float32), (self.w, self.h), interpolation=cv2.INTER_NEAREST)
        self.faz = cv2.GaussianBlur(self.faz, (0, 0), 5)

    def _maske(self, s):
        if not s.get("yer"):
            return np.ones((self.h, self.w), np.float32)
        m = np.zeros((self.h, self.w), np.float32)
        cv2.fillPoly(m, [np.array([[x * self.w, y * self.h] for x, y in s["yer"]], np.int32)], 1.0)
        m = cv2.GaussianBlur(m, (0, 0), s.get("yumusak", 7))
        if s.get("bag"):                                 # grows with the distance from where the cloth is held
            ax, ay = s["bag"]
            d = np.hypot((self.u - ax) * self.w, (self.v - ay) * self.h)
            m *= np.clip(d / max(1.0, float((d * (m > 0.5)).max())), 0, 1) ** 1.25
        return m

    def kare(self, t):
        dx, dy = np.zeros((self.h, self.w), np.float32), np.zeros((self.h, self.w), np.float32)
        isik = None
        bird = self.w / 768
        for s in self.spec:
            tip, m, a = s["tip"], s["m"], s.get("genlik", 6) * bird
            if tip == "dalga":
                kx, ky = s.get("yol", (6.0, 4.0))        # how many waves fit along the cloth
                w = 2 * math.pi * t / s.get("sure", 1.8)
                f = 2 * math.pi * (self.u * kx + self.v * ky)
                n = np.sin(f - w) + 0.45 * np.sin(f * 1.7 - w * 1.31 + 1.1)
                ex, ey = s.get("yon", (0.35, 1.0))
                dx += a * ex * n * m
                dy += a * ey * n * m
            elif tip == "ates":
                f = self.v * 46
                n = np.sin(f + t * 11) * 0.6 + np.sin(f * 0.55 + t * 7.3 + 1) * 0.6
                y0, y1 = min(p[1] for p in s["yer"]), max(p[1] for p in s["yer"])
                ust = np.clip((y1 - self.v) / max(1e-3, y1 - y0), 0, 1) ** 1.3   # the tip moves, the root stays
                dx += a * n * m * ust
                dy += a * 0.9 * (math.sin(t * 6.1) + 0.6 * math.sin(t * 9.7 + 2)) * m * ust
                b = 1 + 0.10 * (math.sin(t * 8.3) * math.sin(t * 3.1 + 1)) * cv2.GaussianBlur(m, (0, 0), s.get("hale", 40)) * 2
                isik = b if isik is None else isik * b
            elif tip == "kay":
                x = min(1.0, max(0.0, t / s.get("sure", 2.4)))
                e = x * x * (3 - 2 * x)
                dx -= s["yon"][0] * bird * e * m
                dy -= s["yon"][1] * bird * e * m
            elif tip == "parla":
                b = 1 + s.get("guc", 0.38) * self.sicak * (np.sin(t * 7.9 + self.faz * 3) * 0.6 + np.sin(t * 12.7 + self.faz * 5) * 0.4)
                isik = b if isik is None else isik * b
                dy += 1.3 * bird * self.sicak * np.sin(t * 9 + self.faz * 4)
        zx = zy = 0.0
        for s in self.spec:
            if s["tip"] == "zipla":
                w = 2 * math.pi * s.get("hz", 2.2) * t
                zy += s.get("genlik", 7) * bird * (abs(math.sin(w / 2)) - 0.6)
                zx += s.get("genlik", 7) * 0.35 * bird * math.sin(w / 2)
        out = self._cek(dx + zx, dy + zy)
        for s in self.spec:
            if s["tip"] != "akis":
                continue
            P = s.get("sure", 5.0)
            vx, vy = s.get("hiz", (6.0, 0.0))
            top = None
            for faz in (0.0, 0.5):                        # two copies half a cycle apart, each fading at its reset
                p = (t / P + faz) % 1.0
                k = self._cek(dx + zx - vx * bird * P * (p - 0.5) * s["m"], dy + zy - vy * bird * P * (p - 0.5) * s["m"])
                ag = 0.5 - 0.5 * math.cos(2 * math.pi * p)
                top = k * ag if top is None else top + k * ag
            g = cv2.resize(np.clip(s["m"] * 1.6, 0, 1), (self.W, self.H), interpolation=cv2.INTER_LINEAR)[..., None]
            out = out * (1 - g) + top * g
        if isik is not None:
            out = out * cv2.resize(isik.astype(np.float32), (self.W, self.H), interpolation=cv2.INTER_LINEAR)[..., None]
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))

    def _cek(self, dx, dy):
        q = self.W / self.w
        mx = cv2.resize(((self.xx + dx + 0.5) * q - 0.5).astype(np.float32), (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        my = cv2.resize(((self.yy + dy + 0.5) * q - 0.5).astype(np.float32), (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        return cv2.remap(self.src, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101).astype(np.float32)
