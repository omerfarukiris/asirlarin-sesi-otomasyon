"""3B öğelere boyalı görünüm (20 Ara 2026): Blender'ın iki geçişi birleşir.
a_####.png = her şey (resim + 3B öğeler), b_####.png = yalnız 3B öğeler, saydam arka planlı.
Öğeler OpenCV'nin kenar koruyan stilize filtresiyle fırça dokusu alır, kenarları biraz yumuşar ve resmin
üstüne konur; resmin kendisine dokunulmaz (zaten boyalı). Kullanım: python boya.py <klasör> <çıktı.mp4> [ses]"""
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

kl, out = Path(sys.argv[1]), sys.argv[2]
ses = sys.argv[3] if len(sys.argv) > 3 else None
kareler = sorted(kl.glob("a_*.png"))
ff = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1080x1920", "-r", os.environ.get("BOYA_FPS", "24"), "-i", "-"]
if ses:
    ff += ["-ss", "0", "-i", ses, "-map", "0:v", "-map", "1:a", "-shortest", "-c:a", "aac", "-b:a", "160k"]
ff += ["-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]


def oku(yol, bayrak):   # cv2.imread Windows'ta "Ömer Faruk İriş" gibi yolları açamıyor
    try:
        return cv2.imdecode(np.fromfile(str(yol), np.uint8), bayrak)
    except (OSError, cv2.error):
        return None


p = subprocess.Popen(ff, stdin=subprocess.PIPE)
for a in kareler:
    tam = oku(a, cv2.IMREAD_COLOR)
    b = oku(kl / a.name.replace("a_", "b_"), cv2.IMREAD_UNCHANGED)
    if b is not None and b.shape[2] == 4:
        al = b[..., 3:4].astype(np.float32) / 255
        boyali = cv2.stylization(tam, sigma_s=12, sigma_r=0.25)      # brush texture for the elements only
        al = cv2.GaussianBlur(al, (0, 0), 1.0)[..., None]
        tam = (tam * (1 - al * 0.85) + boyali * (al * 0.85)).astype(np.uint8)
    p.stdin.write(cv2.resize(tam, (1080, 1920)).tobytes())
p.stdin.close()
p.wait()
print("BOYA BITTI", out, len(kareler))
