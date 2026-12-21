"""Laptop işçisi (21 Ara 2026): Blender çekimlerini kullanıcının RTX 4070'li laptopu yapar.

Kuyruk, deponun `isler` release'i. Depo herkese açık olduğu için her şey şifreli:
  laptop_acik.pem  laptopun açık anahtarı (özel anahtarı laptoptan çıkmaz; MEDYA_KEY laptopa hiç gitmez)
  <id>.is          iş: tek kullanımlık anahtar (RSA-OAEP ile laptopa) + Fernet(resim, derinlik, süre)
  <id>.aldim       laptop işe başladı
  <id>.sonuc / <id>.hata   aynı tek kullanımlık anahtarla şifreli klip ya da hata metni
Laptop 4 dakikada işi almazsa kapalı sayılır; çağıran eski yoluyla devam eder, video asla beklemede kalmaz.

İşçi (laptopta): python -m media.laptop"""
import base64
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

DEPO = "omerfarukiris/asirlarin-sesi-otomasyon"
TAG = os.environ.get("LAPTOP_TAG", "isler")
ACIK = "laptop_acik.pem"
ANAHTAR = Path(os.environ.get("LAPTOP_ANAHTAR", Path.home() / "asirlar" / "ozel" / "laptop.pem"))
ALMA_SN = 240          # laptop must claim the job within this
BITIRME_SN = 40 * 60   # and finish within this
OMUR_SN = 2 * 3600     # older jobs are leftovers of a dead run
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


class LaptopYok(RuntimeError):
    """The laptop is off or not set up."""


def _gh(*args, check=True, timeout=600):
    r = subprocess.run(["gh", *args, "-R", DEPO], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError("gh " + " ".join(args[:2]) + ": " + r.stderr[-200:])
    return r


def _liste():
    """{asset name: age in seconds}; None when the release does not exist."""
    r = _gh("release", "view", TAG, "--json", "assets", check=False, timeout=60)
    if r.returncode != 0:
        if "not found" in r.stderr.lower():
            return None
        raise RuntimeError("gh release view: " + r.stderr[-200:])
    from datetime import datetime
    return {a["name"]: time.time() - datetime.fromisoformat(a["createdAt"].replace("Z", "+00:00")).timestamp()
            for a in json.loads(r.stdout)["assets"]}


def _koy(ad, veri: bytes):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / ad
        p.write_bytes(veri)
        for deneme in range(4):
            r = _gh("release", "upload", TAG, str(p), "--clobber", check=False)
            if r.returncode == 0:
                return
            time.sleep(5 * (deneme + 1))
    raise RuntimeError(f"{ad} yüklenemedi: {r.stderr[-200:]}")


def _al(ad) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        _gh("release", "download", TAG, "-p", ad, "-D", d)
        return (Path(d) / ad).read_bytes()


def _sil(*adlar):
    for ad in adlar:
        _gh("release", "delete-asset", TAG, ad, "-y", check=False, timeout=60)


# ---------------------------------------------------------------- bulut / Mac: iş ver, sonucu al
def ok_klibi(resim: Path, derinlik: Path, out: Path, sn: float, sancak=None, fps=30):
    """The arrow shot, rendered on the laptop. LaptopYok when it is off; RuntimeError when the shot failed."""
    var = _liste()
    if not var or ACIK not in var:
        raise LaptopYok("laptop kurulmamış")
    acik = serialization.load_pem_public_key(_al(ACIK))
    tek = Fernet.generate_key()
    is_ = {"sn": sn, "fps": fps, "sancak": sancak or "",
           "resim": base64.b64encode(Path(resim).read_bytes()).decode(),
           "derinlik": base64.b64encode(Path(derinlik).read_bytes()).decode()}
    kimlik = f"ok-{int(time.time())}-{secrets.token_hex(4)}"
    try:
        _koy(kimlik + ".is", acik.encrypt(tek, OAEP) + Fernet(tek).encrypt(json.dumps(is_).encode()))
        t = time.time()
        alindi = False
        while time.time() - t < BITIRME_SN:
            time.sleep(15)
            try:
                var = _liste() or {}
            except (RuntimeError, subprocess.TimeoutExpired):
                continue   # GitHub hiccup: look again
            if kimlik + ".sonuc" in var:
                Path(out).write_bytes(Fernet(tek).decrypt(_al(kimlik + ".sonuc")))
                try:
                    _klip_kontrol(out, sn)
                except Exception:
                    Path(out).unlink(missing_ok=True)
                    raise
                return out
            if kimlik + ".hata" in var:
                raise RuntimeError("laptop: " + Fernet(tek).decrypt(_al(kimlik + ".hata")).decode()[:300])
            alindi = alindi or kimlik + ".aldim" in var
            if not alindi and time.time() - t > ALMA_SN:
                raise LaptopYok("laptop işi almadı (kapalı olabilir)")
        raise RuntimeError("laptop zamanında bitiremedi")
    finally:
        _sil(*(kimlik + s for s in (".is", ".aldim", ".sonuc", ".hata")))


def _klip_kontrol(p, sn):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", str(p)], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    v = (d.get("streams") or [{}])[0]
    if (v.get("width"), v.get("height")) != (1080, 1920) or abs(float(d["format"]["duration"]) - sn) > 0.5:
        raise RuntimeError("laptoptan gelen klip bozuk")


# ---------------------------------------------------------------- laptop: işçi
def _ozel():
    if not ANAHTAR.exists():
        ANAHTAR.parent.mkdir(parents=True, exist_ok=True)
        k = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        ANAHTAR.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                            serialization.NoEncryption()))
        os.chmod(ANAHTAR, 0o600)
    return serialization.load_pem_private_key(ANAHTAR.read_bytes(), None)


def _soyle(m):
    print(time.strftime("%d.%m %H:%M:%S"), m, flush=True)


def _yap(kimlik, ozel):
    from media import blender_sahne
    veri = _al(kimlik + ".is")
    n = ozel.key_size // 8
    f = Fernet(ozel.decrypt(veri[:n], OAEP))
    is_ = json.loads(f.decrypt(veri[n:]))
    _koy(kimlik + ".aldim", b"1")
    try:
        sn, fps = float(is_["sn"]), int(is_["fps"])
        if not (0.5 <= sn <= 20 and fps in (24, 25, 30) and is_["sancak"] in ("", "bizans")):
            raise ValueError("geçersiz iş")
        with tempfile.TemporaryDirectory(prefix="is_") as d:
            d = Path(d)
            (d / "resim.png").write_bytes(base64.b64decode(is_["resim"]))
            (d / "derinlik.png").write_bytes(base64.b64decode(is_["derinlik"]))
            t = time.time()
            blender_sahne.ok_klibi(d / "resim.png", d / "derinlik.png", d / "klip.mp4", sn, is_["sancak"], fps)
            _koy(kimlik + ".sonuc", f.encrypt((d / "klip.mp4").read_bytes()))
            _soyle(f"bitti: {sn:.1f} sn'lik çekim {time.time() - t:.0f} sn sürdü")
    except Exception as e:  # noqa: BLE001
        _soyle(f"olmadı: {e}")
        _koy(kimlik + ".hata", f.encrypt(str(e)[:300].encode()))


def calis():
    kilit = socket.socket()   # one worker at a time
    try:
        kilit.bind(("127.0.0.1", 47653))
    except OSError:
        _soyle("işçi zaten çalışıyor")
        return
    ozel = _ozel()
    acik = ozel.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    hazir, bakilan = False, set()
    while True:
        try:
            if not hazir:
                var = _liste()
                if var is None:
                    _gh("release", "create", TAG, "--title", f"{TAG} (otomatik)", "--notes",
                        "Laptop iş kuyruğu (şifreli)", "--latest=false")
                    var = {}
                if ACIK not in var or _al(ACIK) != acik:
                    _koy(ACIK, acik)
                hazir = True
                _soyle("HAZIR: iş bekleniyor. Bu pencere açık kalsın (küçültebilirsin).")
            var = _liste() or {}
            for ad in sorted(var):
                k = ad[:-3]
                if not ad.endswith(".is") or k in bakilan or var[ad] > OMUR_SN \
                        or k + ".sonuc" in var or k + ".hata" in var:
                    continue
                bakilan.add(k)
                _soyle(f"iş geldi: {k}")
                _yap(k, ozel)
        except Exception as e:  # noqa: BLE001  (internet kesilse de işçi yaşar)
            _soyle(f"bağlantı sorunu, yeniden denenecek: {str(e)[:200]}")
            time.sleep(30)
        time.sleep(30)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    calis()
