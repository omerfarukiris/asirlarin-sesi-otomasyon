"""Sound effects under the narration (owner, 10 Dec 2026: "diğerleri güzel olmuş", no transition whoosh).

- (14 Dec 2026: the headline swoosh is gone too, it sounded like a sudden gust of wind)
- one deep drum hit on the last headline's second line (the climax),
- a very soft ambience bed chosen from the story (river, sea or fire; otherwise none).

The sounds were made once with earshot (free, MIT, no licence issues) and live in assets/sfx.
`events()` turns a storyboard into a small list; mix.mix() lays it under the voice and the music.
"""
import json
from pathlib import Path

SFX = Path(__file__).resolve().parent.parent / "assets" / "sfx"
PEAK = {"baslik.mp3": 0.85, "vurgu.mp3": 0.01}      # where each file's peak is (s)
VOL = {"baslik.mp3": 0.30, "vurgu.mp3": 0.45}
AMB_VOL = 0.10
AMB = (("nehir.mp3", (" nil", "nehir", "ırmak", "fırat", "dicle", " çay ", " su ", "köprü", "river", "nile", "stream")),
       ("deniz.mp3", ("deniz", "gemi", "kıyı", "okyanus", "liman", "donanma", "dalga", "boğaz", "haliç", " sea",
                      "ship", "ocean", "shore", "waves", "harbor", "fleet")),
       ("ates.mp3", (" gece", "ateş", "kamp", "çadır", " mum ", "karanlık", "night", "campfire", "candle", " tent")),
       (None, ()))   # no match -> silence (owner, 14 Dec 2026: "bir anda anlamsız rüzgar sesi"; wind removed)


def _norm(w):  # Turkish-aware: "PLANI" -> "planı", not "plani"
    return w.replace("I", "ı").replace("İ", "i").lower().strip(".,!?:;'\"…")


def ambience(text):
    t = " " + text.lower() + " "
    best = max(AMB[:-1], key=lambda a: sum(t.count(k) for k in a[1]))
    return best[0] if sum(t.count(k) for k in best[1]) >= 2 else AMB[-1][0]


# ---------------------------------------------------------------- scene-bound details (20 Dec 2026)
# Owner: "bayrak sesi, rüzgâr sesi gibi ince ayrıntılar eklensin". Every sound belongs to what that scene shows or
# says, starts and ends with the scene (soft fades, never "bir anda"), and sits well under the voice.
# A scene's words = its narration + its picture description (script.json next to the storyboard) + its effects.
YATAK = (   # (file, words, volume): beds that last the whole scene
    ("ordu_toynak.mp3", ("atlı", "süvari", "hücum", "dörtnala", "akın", "cavalry", "riders", "horsemen", "galloping",
                         "charge"), 0.16),
    ("bayrak_dongu.mp3", ("sancak", "bayrak", "banner", "flag", "standard", "pennant"), 0.09),
    ("ruzgar.mp3", ("fırtına", "rüzgâr", "rüzgar", "geçit", "dağ", "storm", "wind", "mountain pass", "ridge", "cliff",
                    "dune", "desert"), 0.05),
    ("ates.mp3", ("yangın", "alev", "yanıyor", "meşale", "fire", "flames", "burning", "torch", "campfire"), 0.10),
)
TEK = (   # (file, words, volume, offset in the scene): one-off sounds
    ("kilic_cekme.mp3", ("kılıç çek", "kılıcını çek", "kılıçlar çekil", "drawn sword", "draws his sword"), 0.30, 0.4),
    ("gok_gurultusu.mp3", ("şimşek", "gök gürül", "fırtına kopt", "thunder", "lightning"), 0.22, 0.3),
    ("kanat.mp3", ("kartal", "şahin", "kuşlar havalan", "eagle", "falcon", "birds take flight"), 0.18, 0.6),
    ("at_kisnemesi.mp3", ("at kişne", "atlar kişne", "rearing horse", "horse rears"), 0.22, 0.5),
)


def _sahne_metni(sb, i, script):
    sc = sb["scenes"][i]
    off = sb.get("offset", 0.4)
    en = sb["scenes"][i + 1]["start"] if i + 1 < len(sb["scenes"]) else 1e9
    soz = " ".join(w["w"] for w in sb["words"] if sc["start"] <= w["s"] + off < en)
    tarif = ""
    if script and i < len(script.get("scenes", [])):
        tarif = script["scenes"][i].get("image_prompt", "") + " " + script["scenes"][i].get("narration", "")
    return (" " + soz + " " + tarif + " ").lower(), en


def sahne_sesleri(sb, script=None):
    """Beds and one-offs per scene: [{"f", "t", "d", "v", "yatak": bool}]."""
    out, son = [], None
    n = len(sb["scenes"])
    for i, sc in enumerate(sb["scenes"]):
        metin, en = _sahne_metni(sb, i, script)
        en = min(en, sc.get("end", en))
        t0, d = float(sc["start"]), max(0.5, min(en, 1e4) - float(sc["start"]))
        if i == n - 1:
            d = min(d, 12.0)
        for f, kelime, v in YATAK:
            if any(k in metin for k in kelime) and (SFX / f).exists():
                out.append({"f": f, "t": round(t0, 2), "d": round(d, 2), "v": v, "yatak": True})
        for f, kelime, v, o in TEK:
            if any(k in metin for k in kelime) and (SFX / f).exists():
                out.append({"f": f, "t": round(t0 + o, 2), "v": v})
        if "arrows" in (sc.get("fx") or []):   # an arrow volley: bows, the hiss of the flight, the hits
            for dalga in range(1 if d < 4.5 else 2):
                b = t0 + 0.25 + dalga * 2.2
                for k, dt in enumerate((0.0, 0.09, 0.21, 0.33)):
                    out.append({"f": "yay.mp3", "t": round(b + dt, 2), "v": 0.22 - k * 0.03})
                for k, dt in enumerate((0.55, 0.7, 0.86, 1.02)):
                    out.append({"f": "ok_vizilti.mp3", "t": round(b + dt, 2), "v": 0.20})
                for k, dt in enumerate((1.35, 1.48, 1.66, 1.9, 2.05)):
                    out.append({"f": "ok_saplanma.mp3", "t": round(b + dt, 2), "v": 0.16})
    return out


def events(sb_path, extra=""):
    """[{"f": file, "t": second the peak should land on}] plus {"amb": bed} for one storyboard."""
    sb = json.loads(Path(sb_path).read_text())
    off, words = sb.get("offset", 0.4), sb["words"]
    ev, last = [], None
    for i, sc in enumerate(sb["scenes"]):
        hl = sc.get("headline") or ""
        if not hl:
            continue
        st = sc["start"] + 0.05 if i else 0.25
        en = sb["scenes"][i + 1]["start"] if i + 1 < len(sb["scenes"]) else 1e9
        bottom = hl.partition("|")[2].strip()
        key = _norm(bottom.split()[0]) if bottom else ""
        t2 = next((w["s"] + off for w in words if key and st <= w["s"] + off < en and _norm(w["w"]).startswith(key[:5])),
                  None)
        if t2:
            last = t2
    if last:
        ev.append({"f": "vurgu.mp3", "t": round(last, 2)})
    text = " ".join(w["w"] for w in words) + " " + extra
    try:
        script = json.loads((Path(sb_path).parent / "script.json").read_text())
    except Exception:  # noqa: BLE001
        script = None
    sahne = sahne_sesleri(sb, script)
    amb = ambience(text)
    if any(e["f"] == amb for e in sahne):   # the scene beds already carry it, where it belongs
        amb = None
    return {"ev": ev, "amb": amb, "sahne": sahne}


def filter_parts(sfx, first_input, dur):
    """ffmpeg inputs and filter chains for the effects; returns (inputs, chains, labels)."""
    if not sfx:
        return [], [], []
    inputs, chains, labels = [], [], []
    n = first_input
    if sfx.get("amb") and (SFX / sfx["amb"]).exists():
        inputs += ["-stream_loop", "-1", "-i", str(SFX / sfx["amb"])]
        chains.append(f"[{n}:a]atrim=0:{dur:.2f},asetpts=PTS-STARTPTS,volume={AMB_VOL},"
                      f"afade=t=in:d=2,afade=t=out:st={max(0, dur - 2.5):.2f}:d=2.5[amb]")
        labels.append("[amb]")
        n += 1
    for k, e in enumerate(sfx.get("ev", [])):
        f = SFX / e["f"]
        if not f.exists():
            continue
        inputs += ["-i", str(f)]
        d = max(0, int((e["t"] - PEAK.get(e["f"], 0)) * 1000))
        chains.append(f"[{n}:a]adelay={d}:all=1,volume={VOL.get(e['f'], 0.3)}[fx{k}]")
        labels.append(f"[fx{k}]")
        n += 1
    for k, e in enumerate(sfx.get("sahne", [])):
        f = SFX / e["f"]
        if not f.exists():
            continue
        dl = max(0, int(e["t"] * 1000))
        if e.get("yatak"):
            d = float(e["d"])
            fi = min(1.2, d / 3)
            inputs += ["-stream_loop", "-1", "-i", str(f)]
            chains.append(f"[{n}:a]atrim=0:{d:.2f},asetpts=PTS-STARTPTS,volume={e['v']},afade=t=in:d={fi:.2f},"
                          f"afade=t=out:st={max(0, d - fi - 0.2):.2f}:d={fi + 0.2:.2f},adelay={dl}:all=1[sh{k}]")
        else:
            inputs += ["-i", str(f)]
            chains.append(f"[{n}:a]adelay={dl}:all=1,volume={e['v']}[sh{k}]")
        labels.append(f"[sh{k}]")
        n += 1
    return inputs, chains, labels
