"""Free pictures (20 Dec 2026, owner: "tamamen ücretsiz olsun"): the Gemini prepaid balance ran out and
Gemini image models have no free API tier. FLUX.1 [schnell] (Black Forest Labs, Apache-2.0: free for
commercial use) draws them instead, through two free routes, tried in order:

1. hf    — the official FLUX.1-schnell Space on Hugging Face (ZeroGPU), via gradio_client. HF_TOKEN (a free
           account's read token) raises the daily quota; without it the anonymous quota is used.
2. sdcpp — the same model run on the machine's own CPU with stable-diffusion.cpp (MIT) and a 4-bit GGUF copy.
           No account, no quota; slow (minutes per picture), so it is the fallback.

Never prints secrets."""
import os
import shutil
import subprocess
import time
from pathlib import Path

W, H = 768, 1344          # 9:16, multiples of 64; media/render.py upscales and sharpens
CACHE = Path(os.environ.get("SDCPP_CACHE", Path.home() / ".cache" / "sdcpp"))
SDCPP_REL = "https://github.com/leejet/stable-diffusion.cpp/releases"
MODELLER = {   # (file, url) — all Apache-2.0 / MIT weights mirrored on Hugging Face
    "flux1-schnell-q4_0.gguf": "https://huggingface.co/second-state/FLUX.1-schnell-GGUF/resolve/main/flux1-schnell-Q4_0.gguf",
    "ae.safetensors": "https://huggingface.co/second-state/FLUX.1-schnell-GGUF/resolve/main/ae.safetensors",
    "clip_l.safetensors": "https://huggingface.co/second-state/FLUX.1-schnell-GGUF/resolve/main/clip_l.safetensors",
    "t5xxl-q4_0.gguf": "https://huggingface.co/second-state/FLUX.1-schnell-GGUF/resolve/main/t5xxl-Q4_0.gguf",
}


def _log(msg):
    try:
        from huzur import log
        log(msg)
    except Exception:  # noqa: BLE001
        print(msg, flush=True)


def _png(src: Path, out: Path):
    from PIL import Image
    im = Image.open(src).convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "PNG")
    return out


def hf(prompt: str, out: Path, seed: int) -> Path:
    from gradio_client import Client
    tok = os.environ.get("HF_TOKEN") or None
    c = Client("black-forest-labs/FLUX.1-schnell", token=tok, verbose=False)
    r = c.predict(prompt=prompt[:1800], seed=seed, randomize_seed=False, width=W, height=H,
                  num_inference_steps=4, api_name="/infer")
    return _png(Path(r[0] if isinstance(r, (list, tuple)) else r), out)


def _boyut(url: str) -> int:
    """The real size of a download (follows redirects); 0 when the server does not say."""
    r = subprocess.run(["curl", "-sIL", "--retry", "3", url], capture_output=True, text=True, timeout=120)
    n = [int(x.split(":", 1)[1]) for x in r.stdout.lower().splitlines() if x.startswith("content-length:")]
    return n[-1] if n else 0


def _indir(url: str, dst: Path, boyut: int = 0):
    """Download with resume; the file counts only once it has its full size (20 Dec 2026: a zip came in cut short)."""
    boyut = boyut or _boyut(url)
    if dst.exists() and (dst.stat().st_size == boyut if boyut else dst.stat().st_size > 1_000_000):
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    for _ in range(6):
        subprocess.run(["curl", "-sSL", "--retry", "3", "-C", "-", "-o", str(tmp), url], timeout=3600)
        if tmp.exists() and (not boyut or tmp.stat().st_size == boyut):
            tmp.replace(dst)
            return
        if tmp.exists() and boyut and tmp.stat().st_size > boyut:
            tmp.unlink()
        time.sleep(10)
    raise RuntimeError(f"indirilemedi: {dst.name}")


def _sd_bin() -> Path:
    """The stable-diffusion.cpp CLI: a release build for this OS (Linux in the cloud), else a local build."""
    for name in ("sd", "sd-cli"):
        p = shutil.which(name)
        if p:
            return Path(p)
    b = CACHE / "bin" / "sd"
    if b.exists():
        return b
    import json
    import platform
    import urllib.request
    rel = json.load(urllib.request.urlopen("https://api.github.com/repos/leejet/stable-diffusion.cpp/releases/latest",
                                           timeout=60))
    sistem = {"Linux": "Linux", "Darwin": "Darwin"}[platform.system()]
    want = [a for a in rel["assets"] if sistem in a["name"] and a["name"].endswith(".zip")
            and ("x86_64" in a["name"] or sistem == "Darwin") and "cuda" not in a["name"].lower()
            and "vulkan" not in a["name"].lower() and "rocm" not in a["name"].lower()]
    if not want:
        raise RuntimeError("stable-diffusion.cpp: uygun derleme yok")
    z = CACHE / "bin" / want[0]["name"]
    _indir(want[0]["browser_download_url"], z, int(want[0].get("size") or 0))
    subprocess.run(["unzip", "-o", "-q", str(z), "-d", str(z.parent)], check=True)
    for cand in z.parent.rglob("*"):
        if cand.is_file() and cand.name in ("sd", "sd-cli"):
            cand.chmod(0o755)
            if cand != b:
                shutil.copy2(cand, b)
                b.chmod(0o755)
            return b
    raise RuntimeError("stable-diffusion.cpp: sd bulunamadı")


def sdcpp(prompt: str, out: Path, seed: int) -> Path:
    for f, u in MODELLER.items():
        _indir(u, CACHE / f)
    sd = _sd_bin()
    tmp = out.with_name(out.stem + "_sd.png")
    cmd = [str(sd), "--diffusion-model", str(CACHE / "flux1-schnell-q4_0.gguf"), "--vae", str(CACHE / "ae.safetensors"),
           "--clip_l", str(CACHE / "clip_l.safetensors"), "--t5xxl", str(CACHE / "t5xxl-q4_0.gguf"),
           "-p", prompt[:1800], "--cfg-scale", "1.0", "--sampling-method", "euler", "--steps", "4",
           "-W", str(W), "-H", str(H), "-s", str(seed), "-o", str(tmp), "-t", str(os.cpu_count() or 4)]
    t = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0 or not tmp.exists():
        raise RuntimeError(f"sd.cpp: {r.stderr[-300:]}")
    _log(f"resim (yerel FLUX) {time.time() - t:.0f} sn")
    _png(tmp, out)
    tmp.unlink(missing_ok=True)
    return out


def cloudflare(prompt: str, out: Path, seed: int) -> Path:
    """Cloudflare Workers AI, FLUX.2 [klein] 4B (Apache-2.0). Free plan: 10,000 neurons a day; a 768x1344
    picture is ~103 neurons, so ~95 pictures a day. Draws 9:16 directly in 2-3 s (20 Dec 2026). Needs
    CF_ACCOUNT_ID and CF_API_TOKEN (a token limited to Workers AI). FLUX.1 schnell (square, cropped) is the
    fallback model there."""
    import base64
    import requests
    acc, tok = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not (acc and tok):
        try:
            from config import secrets
            acc, tok = acc or secrets().get("CF_ACCOUNT_ID"), tok or secrets().get("CF_API_TOKEN")
        except Exception:  # noqa: BLE001
            pass
    if not (acc and tok):
        raise RuntimeError("Cloudflare anahtarı yok")
    kok = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/"
    h = {"Authorization": f"Bearer {tok}"}
    # 20 Dec 2026, owner picked FLUX.1 schnell (samples 2 and 3): schnell first (square, cropped to 9:16 below),
    # FLUX.2 klein 4B only if schnell fails
    j = {}
    for model in (["flux-1-schnell", "flux-2-klein-4b"] if not os.environ.get("CF_KLEIN_ONCE") else ["flux-2-klein-4b"]):
        if model == "flux-1-schnell":
            r = requests.post(kok + model, headers=h, json={"prompt": prompt[:2000], "steps": 4}, timeout=180)
        else:
            r = requests.post(kok + model, headers=h, timeout=180, files={
                "prompt": (None, prompt[:2000]), "width": (None, str(W)), "height": (None, str(H)),
                "steps": (None, "4"), "seed": (None, str(seed))})
        try:
            j = r.json()
        except ValueError:
            j = {}
        if j.get("success"):
            break
    if not j.get("success"):
        raise RuntimeError(f"cloudflare {r.status_code}: {str(j.get('errors'))[:200]}")
    tmp = out.with_name(out.stem + "_cf.jpg")
    tmp.write_bytes(base64.b64decode(j["result"]["image"]))
    from PIL import Image
    im = Image.open(tmp).convert("RGB")
    w, h2 = im.size
    if abs(w / h2 - W / H) > 0.05:   # centre crop to 9:16
        nw = int(h2 * W / H)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h2))
    im.resize((W, H), Image.LANCZOS).save(out, "PNG")
    tmp.unlink(missing_ok=True)
    return out


def image(prompt: str, out: Path, seed: int = 7) -> Path:
    """Draw one picture for free: the Space first (seconds), the local model if the Space is busy or out of quota."""
    hatalar = []
    for ad, f in (("cloudflare", cloudflare), ("hf", hf), ("sdcpp", sdcpp)):   # owner's pick: schnell everywhere
        if ad == "sdcpp" and os.environ.get("GITHUB_ACTIONS") and not os.environ.get("SDCPP_BULUT"):
            continue   # ~49 min a picture on the cloud CPU: it blocks every other job (23 Dec 2026); wait for the quota
        for deneme in range(2 if ad == "hf" else 1):
            try:
                return f(prompt, out, seed)
            except Exception as e:  # noqa: BLE001
                hatalar.append(f"{ad}: {str(e)[:160]}")
                if ad == "hf":
                    time.sleep(20)
                if "anahtarı yok" in str(e) or "ZeroGPU" in str(e):
                    break
    raise RuntimeError("ücretsiz resim çizilemedi: " + " | ".join(hatalar))
