"""Blender aksiyon çekimleri üretim akışında (20 Ara 2026, kullanıcı: "beğendim, bağla").

Ok yağmuru olan sahne (fx: arrows) kendi boyalı resmi ve derinlik haritasıyla Blender'da 3B çekime dönüşür:
izdüşümle kamera, film düzeninde gerçek oranlı oklar, yoldan toz (media/blender/ok_yagmuru_v3.py), 3B öğelere
boyalı geçiş (media/blender/boya.py). Sonuç sahnenin süresinde bir klip olur ve render onu oynatır.
Blender yoksa ya da çekim olmazsa sahne bugünkü 2D ok efektiyle devam eder; bir video asla bunun için durmaz.
Sancak yalnız hikâye açıkça istediğinde (şimdilik yalnız "bizans"); rastgele bayrak çizilmez."""
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent
BETIK = KOK / "blender" / "ok_yagmuru_v3.py"
BOYA = KOK / "blender" / "boya.py"
SURUM = "5.3.1"
BULUT_KLASOR = Path(os.environ.get("BLENDER_CACHE", "/mnt/blender"))


def _log(m):
    try:
        from huzur import log
        log(m)
    except Exception:  # noqa: BLE001
        print(m, flush=True)


def yol():
    for p in (os.environ.get("BLENDER"), "/Applications/Blender.app/Contents/MacOS/Blender", shutil.which("blender"),
              str(BULUT_KLASOR / f"blender-{SURUM}-linux-x64" / "blender"),
              *sorted(map(str, Path(os.environ.get("ProgramFiles", "/yok")).glob("Blender Foundation/*/blender.exe")),
                      reverse=True)):
        if p and Path(p).exists():
            return p
    return None


def kur():
    """Linux runner: the official Blender build (free, GPL) and a software OpenGL for EEVEE (no GPU there)."""
    if yol() or platform.system() != "Linux":
        return yol()
    if not os.access(BULUT_KLASOR.parent, os.W_OK):   # /mnt on the runner belongs to root
        subprocess.run(f'sudo mkdir -p "{BULUT_KLASOR}" && sudo chown "$USER" "{BULUT_KLASOR}"', shell=True, timeout=60)
    BULUT_KLASOR.mkdir(parents=True, exist_ok=True)
    tar = BULUT_KLASOR / f"blender-{SURUM}-linux-x64.tar.xz"
    url = f"https://download.blender.org/release/Blender{SURUM.rsplit('.', 1)[0]}/blender-{SURUM}-linux-x64.tar.xz"
    if not tar.exists():
        subprocess.run(["curl", "-sSL", "--fail", "--retry", "3", "-o", str(tar), url], check=True, timeout=1800)
    subprocess.run(["tar", "-xf", str(tar), "-C", str(BULUT_KLASOR)], check=True, timeout=900)
    subprocess.run("sudo apt-get install -y -qq libegl1 libgl1-mesa-dri libxi6 libxkbcommon0 libxxf86vm1 libxfixes3 "
                   "libxrender1 libsm6 >/dev/null 2>&1 || true", shell=True, timeout=900)
    return yol()


def ok_klibi(resim: Path, derinlik: Path, out: Path, sn: float, sancak=None, fps=30):
    """A Blender arrow-volley clip of `sn` seconds at `fps`; raises on failure."""
    bl = yol() or kur()
    if not bl:
        raise RuntimeError("Blender yok")
    kareler = max(24, int(round(sn * fps)))
    tmp = Path(tempfile.mkdtemp(prefix="okcek_"))
    env = dict(os.environ, OK_FPS=str(fps), OK_SANCAK=sancak or "", BOYA_FPS=str(fps), PYTHONUTF8="1")
    if platform.system() == "Linux":
        env.setdefault("LIBGL_ALWAYS_SOFTWARE", "1")
    t = time.time()
    r = subprocess.run([bl, "-b", "--factory-startup", "-P", str(BETIK), "--", str(resim), str(derinlik), str(tmp),
                        str(kareler)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=5400, env=env)
    if "BLENDER BITTI" not in r.stdout or not list(tmp.glob("a_*.png")):
        raise RuntimeError("blender: " + (r.stderr or r.stdout)[-300:])
    r2 = subprocess.run([sys.executable, str(BOYA), str(tmp), str(out)], capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=1800, env=env)
    shutil.rmtree(tmp, ignore_errors=True)
    if not out.exists():
        raise RuntimeError("boya: " + r2.stderr[-300:])
    _log(f"blender ok çekimi {sn:.1f} sn, {time.time() - t:.0f} sn sürdü")
    return out
