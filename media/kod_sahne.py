"""Kodla çizilen sahneler (7 Ara 2026): animasyonlu harita ve büyük sayı kartı.

Senaryodaki bir sahnede `kod` alanı varsa (`{"tur": "harita"|"sayi", ...}`), o sahnenin arka planı
resim yerine `media/kodsahne/sahne.mjs` ile yazılan bir hyperframes projesinden üretilen klip olur.
Gemini harcamaz. Her hata yakalanır: klip üretilemezse sahne kendi (reuse) resmiyle devam eder.
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent / "kodsahne"
TURLER = ("harita", "sayi")


def _env():
    env = dict(os.environ, HYPERFRAMES_SKIP_SKILLS="1", HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1",
               HYPERFRAMES_NO_UPDATE_CHECK="1")
    return env


def ready():
    """Node bağımlılıkları kurulu mu."""
    return (HERE / "node_modules" / ".bin" / "hyperframes").exists() and shutil.which("node") is not None


def install():
    """Bulutta sadece kod sahnesi gerektiğinde kurar (saatlik işler boşuna ~1 dk harcamasın): paketler +
    hyperframes'in Chrome'u (~/.cache/hyperframes). Yerelde zaten kuruluysa hiçbir şey yapmaz."""
    if not ready():
        if shutil.which("npm") is None:
            raise RuntimeError("npm yok")
        r = subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=HERE, capture_output=True, text=True,
                           timeout=900)
        if r.returncode != 0:
            raise RuntimeError(f"npm ci: {(r.stderr or r.stdout)[-400:]}")
    r = subprocess.run([str(HERE / "node_modules" / ".bin" / "hyperframes"), "browser", "ensure"],
                       cwd=HERE, capture_output=True, text=True, env=_env(), timeout=900)
    if r.returncode != 0:
        raise RuntimeError(f"hyperframes browser: {(r.stderr or r.stdout)[-400:]}")


def valid(kod):
    """Senaryodaki `kod` alanı kullanılabilir mi (eksik/bozuk olan sessizce yok sayılır)."""
    if not isinstance(kod, dict) or kod.get("tur") not in TURLER:
        return False
    if kod["tur"] == "harita":
        pts = [p for p in kod.get("noktalar") or [] if isinstance(p, dict) and p.get("ad")
               and isinstance(p.get("lon"), (int, float)) and isinstance(p.get("lat"), (int, float))
               and -180 <= p["lon"] <= 180 and -80 <= p["lat"] <= 80]
        return 2 <= len(pts) <= 5
    try:
        float(kod.get("sayi"))
        return True
    except (TypeError, ValueError):
        return False


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


def make_clip(kod, out_mp4: Path, seconds: float, timeout=900):
    """`kod` için `seconds` uzunluğunda 1080x1920 klip üretir; başarısızlıkta RuntimeError."""
    if not valid(kod):
        raise RuntimeError(f"geçersiz kod sahnesi: {str(kod)[:120]}")
    install()
    spec = dict(kod, sure=round(float(seconds), 2))
    out_mp4 = Path(out_mp4)
    with tempfile.TemporaryDirectory(prefix="kodsahne_") as tmp:
        tmp = Path(tmp)
        (tmp / "spec.json").write_text(json.dumps(spec, ensure_ascii=False))
        proj = tmp / "proje"
        r = subprocess.run(["node", str(HERE / "sahne.mjs"), str(tmp / "spec.json"), str(proj)],
                           capture_output=True, text=True, cwd=HERE, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"sahne.mjs: {(r.stderr or r.stdout)[-400:]}")
        part = tmp / "klip.mp4"
        r = subprocess.run([str(HERE / "node_modules" / ".bin" / "hyperframes"), "render", "-o", str(part),
                            "--quality", "standard", "--quiet"],
                           capture_output=True, text=True, cwd=proj, env=_env(), timeout=timeout)
        if r.returncode != 0 or not part.exists():
            raise RuntimeError(f"hyperframes render: {(r.stderr or r.stdout)[-600:]}")
        got = _duration(part)
        if got < min(float(seconds), spec_dur(spec)) - 0.3:
            raise RuntimeError(f"klip kısa çıktı: {got:.2f} sn")
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(part), out_mp4)
    return out_mp4


def spec_dur(spec):
    """sahne.mjs'in uyguladığı süre sınırları (harita 4–10, sayı 3–8 sn)."""
    lo, hi = (4, 10) if spec.get("tur") == "harita" else (3, 8)
    return max(lo, min(hi, float(spec.get("sure") or lo)))


if __name__ == "__main__":  # elle deneme: python -m media.kod_sahne spec.json out.mp4 [saniye]
    import sys
    k = json.loads(Path(sys.argv[1]).read_text())
    print(make_clip(k, Path(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else k.get("sure", 6)))
