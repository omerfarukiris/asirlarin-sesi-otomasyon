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
    return {"ev": ev, "amb": ambience(text)}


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
    return inputs, chains, labels
