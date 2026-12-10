"""Depth maps for the paintings (Depth Anything V2 Small, Apache-2.0, ~100 MB, runs on CPU).

`hazirla(run)` writes s*_depth.png next to every s*.png that has none (1 = near, 0 = far).
Never stops a video: on any error the scene simply renders without the 3D movement.
"""
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = "depth-anything/Depth-Anything-V2-Small-hf"
_PIPE = []


def _pipe():
    if not _PIPE:
        import torch
        from transformers import pipeline
        dev = "mps" if torch.backends.mps.is_available() else "cpu"
        _PIPE.append(pipeline("depth-estimation", model=MODEL, device=dev))
    return _PIPE[0]


def hazirla(run: Path, log=print):
    done = 0
    for img in sorted(Path(run).glob("s*.png")):
        if img.stem.endswith("_depth"):
            continue
        out = img.with_name(img.stem + "_depth.png")
        if out.exists() and out.stat().st_mtime >= img.stat().st_mtime:
            continue
        try:
            im = Image.open(img).convert("RGB")
            d = np.asarray(_pipe()(im)["predicted_depth"].squeeze().cpu(), dtype=np.float32)
            d = (d - d.min()) / (d.max() - d.min() + 1e-6)
            Image.fromarray((d * 255).astype("uint8")).resize(im.size, Image.BICUBIC).save(out)
            done += 1
        except Exception as e:  # noqa: BLE001
            log(f"derinlik yapılamadı {img.name}: {e}")
    return done
