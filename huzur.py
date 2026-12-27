"""Huzur Notları otomasyonu — yönetici.

Komutlar:
  plan-week                 gelecek 7 günün 14 yayın yerini planla (stratejist)
  produce [--date D] [--slot N] [--test]   günün videolarını üret ve Telegram'a onaya gönder
  publish SLOT              onaylı videoyu yayınla (1=16:00, 2=20:00)
  bot                       Telegram onay botu (sürekli çalışır)
  analytics                 yayınlanan videoların performansını topla
"""
import argparse
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from zoneinfo import ZoneInfo

from config import (CLOUD, DATA, ROOT, RUNS, SACRED_RULES, SERI_ILK, SLOTS, STYLE_PREFIX, TZ, block, load_json, redact,
                    save_json, slot_time)

TZI = ZoneInfo(TZ)
QUEUE = DATA / "queue.json"
PLAN = DATA / "plan.json"
HISTORY = DATA / "history.json"
SERIES = DATA / "series.json"
INSIGHTS = DATA / "insights.json"
LIBRARY = DATA / "music" / "library.json"
LOG = ROOT / "runs" / "huzur.log"


def now():
    return dt.datetime.now(TZI)


def log(msg):
    line = f"{now():%Y-%m-%d %H:%M:%S} {redact(str(msg))}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(line + "\n")


def notify(text):
    try:
        from publish import telegram
        telegram.send_text(text)
    except Exception as e:  # never crash on notification
        log(f"notify failed: {e}")


# ------------------------------------------------------------------ strategy
def yt_izlenmeler():
    """[{title, views}] of our Shorts, best first: the planner sees both channels (27 Dec 2026)."""
    try:
        import requests
        from publish import youtube
        h = {"Authorization": f"Bearer {youtube.access_token()}"}
        ids, out = [v["id"] for v in youtube.uploads()], []
        for i in range(0, len(ids), 50):
            for x in requests.get(f"{youtube.API}/videos", headers=h, timeout=30, params={
                    "part": "statistics,snippet", "id": ",".join(ids[i:i + 50])}).json().get("items", []):
                out.append({"baslik": x["snippet"]["title"].replace(" #Shorts", ""),
                            "tarih": x["snippet"]["publishedAt"][:10],
                            "izlenme": int(x["statistics"].get("viewCount", 0))})
        return sorted(out, key=lambda v: -v["izlenme"])[:60]
    except Exception as e:  # noqa: BLE001  planning must not stop for this
        log(f"youtube izlenmeleri alınamadı: {type(e).__name__}")
        return []


def plan_week(start: dt.date | None = None, quiet=False, istek=""):
    from agents.llm import run_role
    start = start or now().date()
    hist = load_json(HISTORY, [])[-40:]
    series = load_json(SERIES, {})
    existing = [s for s in load_json(PLAN, {"slots": []})["slots"] if s["date"] < start.isoformat()]
    planned_part = {}
    for s in existing:
        planned_part[s["series_id"]] = max(planned_part.get(s["series_id"], 0), s["part"])
    open_series = [dict(s, next_part=planned_part.get(s["id"], s["done"]) + 1) for s in series.values()
                   if planned_part.get(s["id"], s["done"]) < s["parts"] and not s.get("iptal")]
    rejected = [s["title"] for s in series.values() if s.get("iptal")]  # owner disliked: never plan again
    upcoming = sorted({s["series_title"] for s in existing if s["date"] >= now().date().isoformat()})
    task = json.dumps({
        "start_date": start.isoformat(),
        "dates": [(start + dt.timedelta(d)).isoformat() for d in range(4)],  # 1 series/day (11 Dec 2026)
        "insights": load_json(INSIGHTS, {}).get("summary", []),
        "youtube_izlenme": yt_izlenmeler(),
        "history": hist, "open_series": open_series,
        "already_planned_not_published": upcoming,
        "kullanici_istegi": istek,
        "rejected_never_plan_again": rejected,
        "topic_pool": (DATA / "konu_havuzu.md").read_text()[:12000],
        "ozel_gunler": [g for g in load_json(DATA / "ozel_gunler.json", {}).get("gunler", [])
                        if start.isoformat() <= g["tarih"] <= (start + dt.timedelta(days=3)).isoformat()],
        "ramazan_serisi": [g for g in load_json(DATA / "ramazan_2027.json", {}).get("gunler", [])
                           if start.isoformat() <= g["tarih"] <= (start + dt.timedelta(days=3)).isoformat()],
        "calendar": "2 Ocak 1492 Gırnata; 18 Mart 1915 Çanakkale; 29 Nisan 1916 Kut; 29 Mayıs 1453 İstanbul; "
                    "26 Ağustos 1071 Malazgirt / 1922 Büyük Taarruz; 16 Eylül 1890 Ertuğrul Fırkateyni",
    }, ensure_ascii=False)
    plan = run_role("stratejist", task, tools=("WebSearch",), timeout=1200)
    old = load_json(PLAN, {"slots": []})
    keep = [s for s in old["slots"] if s["date"] < start.isoformat()]
    plan["slots"] = keep + plan["slots"]
    plan["made_at"] = now().isoformat()
    save_json(PLAN, plan)
    for s in plan["slots"]:
        series.setdefault(s["series_id"], {"id": s["series_id"], "title": s["series_title"],
                                           "parts": s["parts"], "done": 0, "summaries": {}})
    save_json(SERIES, series)
    lines = [f"🗓 <b>Haftalık plan</b>\n{plan.get('week_note', '')}\n"]
    for s in plan["slots"]:
        if s["date"] >= start.isoformat():
            lines.append(f"{s['date'][5:]} {bolum_zamani(s):%H:%M} · {s['series_title']} {s['part']}/{s['parts']}")
    if not quiet:
        notify("\n".join(lines))
    log(f"planned {len(plan['slots'])} slots from {start}")
    return plan


def planned_slots(date: str):
    """Slots planned for a day, in publishing order (16:00 series first, part by part)."""
    sl = [str(s["slot"]) for s in load_json(PLAN, {"slots": []})["slots"] if s["date"] == date]
    return sorted(set(sl), key=lambda x: (slot_time(x), x))


def slot_plan(date: dt.date, slot: str):
    plan = load_json(PLAN, {"slots": []})
    hit = [s for s in plan["slots"] if s["date"] == date.isoformat() and str(s["slot"]) == slot]
    if not hit:
        plan_week(date)
        return slot_plan(date, slot)
    return hit[0]


# ------------------------------------------------------------------ music
def pick_music(mood, exclude=(), era=""):
    """Rivals' most-watched Reels sit on soft, sad ney/ud/strings or a wordless ilahi under the voice,
    and the owner liked our first list (ney, ud taksim, ilahi): those favourites come first, sad by
    default. Cinematic tracks only now and then for battle stories; marches only for Ottoman/Seljuk.
    Never one used in the last 10 posts or already offered for this video."""
    lib = load_json(LIBRARY, [])
    recent = {h.get("music_id") for h in load_json(HISTORY, [])[-10:]}
    blocked = set(exclude) | recent
    ok = [m for m in lib if m.get("approved") is not False and m["audio_id"] not in blocked
          and (not m.get("era") or any(e.lower() in (era or "").lower() for e in m["era"]))]
    if not ok:
        ok = [m for m in lib if m.get("approved") is not False and m["audio_id"] not in set(exclude) - recent]
    favs = [m for m in ok if m.get("fav")]
    want = ["huzur", "huzun"] if mood == "huzur" else ["huzun", "huzur"]
    if mood in ("destan", "gerilim") and random.random() < 0.2:  # sometimes a cinematic score for battles
        pool = [m for m in ok if m.get("style") == "sinematik" and m["mood"] in ("destan", "huzun")]
        if pool:
            return random.choice(pool)
    for moods in (want[:1], want, None):
        pool = [m for m in (favs or ok) if moods is None or m["mood"] in moods]
        if pool:
            return random.choice(pool)
    return random.choice(ok) if ok else None


# ------------------------------------------------------------------ production
def anlatim_olcusu():
    """The narration standard (first section of senarist.md) for the roles that edit the script."""
    m = re.search(r"## ÖLÇÜ:.*?(?=\n## )", (ROOT / "prompts" / "senarist.md").read_text(), re.S)
    return m.group(0) if m else ""


def ses_hazir(run: Path, sp):
    """A recorded voice counts only if it tells this plan slot's story under the current narration rules."""
    s = load_json(run / "script.json", {})
    return ((run / "voice.mp3").exists() and s.get("_kural") == SCRIPT_RULES
            and s.get("_plan_key") == f"{sp['series_id']}-{sp['part']}")


def edit_flow(script, sp, prev_summary):
    """Story editor pass: make the narration flow for a listener who knows nothing (no new facts)."""
    from agents.llm import run_role
    try:
        out = run_role("akis_editoru", json.dumps({"bolum_plani": sp, "onceki_bolum_ozeti": prev_summary,
                                                   "onceki_bolum_son_cumleler": prev_part_tail(sp),
                                                   "olcu": anlatim_olcusu(), "senaryo": script}, ensure_ascii=False), timeout=900)
        new = out.get("script") or {}
        same = len(new.get("scenes", [])) == len(script["scenes"]) and all(
            a.get("image_prompt") == b.get("image_prompt") and a.get("reuse") == b.get("reuse")
            for a, b in zip(new["scenes"], script["scenes"]))
        if not same:
            log("flow edit changed the scene layout; keeping the visuals, taking only narration")
            if len(new.get("scenes", [])) != len(script["scenes"]):
                return script
            for a, b in zip(script["scenes"], new["scenes"]):
                a["narration"] = b["narration"]
            new = dict(script, summary=new.get("summary", script.get("summary")))
        log(f"flow edit: {'; '.join(out.get('diagnosis', []))[:300]}")
        keep_kod(script, new)
        return new
    except Exception as e:
        log(f"flow edit skipped: {e}")
        return script


def prev_part_tail(sp, n=3):
    """Last sentences of the previous part of the same series, so part n+1 can open with a bridge."""
    if int(sp.get("part", 1)) <= 1:
        return ""
    for i in load_json(QUEUE, []) + load_json(DATA / "queue_arsiv.json", []):
        if i.get("series_id") == sp["series_id"] and int(i.get("part", 0)) == int(sp["part"]) - 1:
            sc = load_json(RUNS / i["date"] / f"slot{i['slot']}" / "script.json", {})
            lines = [x.get("narration", "") for x in sc.get("scenes", [])]
            return " ".join(lines[-n:])
    return ""


def series_music(sp):
    """Parts of one series share their music: part n+1 continues the song where part n stopped."""
    from media import mix
    if int(sp.get("part", 1)) <= 1:
        return None
    prev = next((i for i in load_json(QUEUE, []) if i.get("series_id") == sp["series_id"]
                 and int(i.get("part", 0)) == int(sp["part"]) - 1 and (i.get("music") or {}).get("embedded")), None)
    if not prev:
        return None
    m = {k: v for k, v in prev["music"].items() if k != "sus"}   # the silences belong to that part's narration
    lib = {x["audio_id"]: x for x in mix.library()}
    length = lib.get(m["audio_id"], {}).get("length") or 0
    nxt = float(m.get("start", 0)) + float((prev.get("checks") or {}).get("duration", 60))
    full = dict(lib.get(m["audio_id"], {}), **{k: v for k, v in m.items() if k != "start"})
    here = mix.section_at(full, nxt)
    if (length and nxt > length - 40) or (here and here.get("tur") not in mix.BED_TYPES):
        # continuing would run out or land on a sung verse / outro: same song, another fitting part
        alt = mix.best_start(full, sp.get("mood", "huzun"), avoid=[float(prev["music"].get("start", -1))])
        nxt = alt if alt is not None else float((full.get("starts") or [0])[0])
    m["start"] = nxt
    return m


def write_script(sp, prev_summary):
    from agents.llm import run_role
    hist = load_json(HISTORY, [])[-14:]
    when = "hemen şimdi, profilde (serinin bölümleri aynı akşam birer saat arayla yayınlanıyor)"
    from media import budget
    task = json.dumps({"bolum_plani": sp, "onceki_bolum_ozeti": prev_summary,
                       "yeni_resim_hakki": SERBEST_RESIM_HAKKI,
                       "onceki_bolum_son_cumleler": prev_part_tail(sp), "sonraki_bolum_zamani": when,
                       "history": [{k: h.get(k) for k in ("hook_type", "structure", "palette", "title")} for h in hist]},
                      ensure_ascii=False)
    script = edit_flow(run_role("senarist", task, timeout=900), sp, prev_summary)
    for attempt in range(2):
        chk = run_role("dogrulayici", json.dumps(script, ensure_ascii=False),
                       tools=("WebSearch", "WebFetch"), timeout=1500)
        if chk.get("ok"):
            keep_kod(script, chk["script"])
            script = chk["script"]
            script["_factcheck"] = {"changes": chk.get("changes", []), "sources": chk.get("sources_checked", [])}
            return script
        log(f"factcheck rejected: {chk.get('reason')}")
        script = edit_flow(run_role("senarist", task + f"\n\nÖnceki taslak reddedildi: {chk.get('reason')}",
                                    timeout=900), sp, prev_summary)
    raise RuntimeError("script failed fact-check twice")


def keep_kod(old, new):
    """An editor that returns the script without a scene's `kod` (map / number card) loses it by accident:
    put it back by scene index when the layout is the same (an editor that rewrote it keeps its own)."""
    a, b = old.get("scenes") or [], new.get("scenes") or []
    if len(a) == len(b):
        for x, y in zip(a, b):
            if x.get("kod") and "kod" not in y:
                y["kod"] = x["kod"]


def prepare_kod(script):
    """Code-drawn scenes (7 Dec 2026): at most one map and one number card, never scene 1. Such a scene needs
    no new painting; its fallback (if the clip cannot be made) is a close-up of the nearest earlier painting."""
    from media import kod_sahne
    scenes, seen = script["scenes"], set()
    for i, sc in enumerate(scenes):
        kod = sc.get("kod")
        if not kod:
            continue
        if i == 0 or not kod_sahne.valid(kod) or kod.get("tur") in seen:
            log(f"kod sahnesi {i + 1} atlandı: {str(kod)[:80]}")
            sc.pop("kod", None)
            continue
        seen.add(kod["tur"])
        if sc.get("image_prompt") or not sc.get("reuse"):
            src = max((k for k in range(i) if not scenes[k].get("kod") and scenes[k].get("image_prompt")
                       and not scenes[k].get("reuse")), default=0)
            sc.update(reuse=src + 1, image_prompt="", motion="close_in", veo=False)
            sc.pop("image", None)


def make_kod_clips(script, sb, run: Path):
    """Render each code scene's clip to the scene's length (after the voice is timed) and point the storyboard
    at it. Any failure only logs: the scene then shows its fallback close-up."""
    kods = [(i, sc["kod"]) for i, sc in enumerate(script["scenes"]) if sc.get("kod")]
    if not kods:
        return
    from media import kod_sahne
    from media.render import XF
    changed = False
    for i, kod in kods:
        s = sb["scenes"][i]
        secs = round(s["end"] - s["start"] + 2 * XF + 0.2, 2)
        out = run / f"s{i + 1}_kod.mp4"
        spec = run / f"s{i + 1}_kod.json"
        want = json.dumps({"kod": kod, "sn": secs}, ensure_ascii=False, sort_keys=True)
        try:
            if not (out.exists() and spec.exists() and spec.read_text() == want):
                kod_sahne.make_clip(kod, out, secs)
                spec.write_text(want)
            s.update(clip=out.name, headline="")
            changed = True
            log(f"kod sahnesi {i + 1}: {kod['tur']} {secs} sn")
        except Exception as e:  # noqa: BLE001 — a code scene must never stop a video
            log(f"kod sahnesi {i + 1} yapılamadı, resimle devam: {e}")
    if changed:
        save_json(run / "storyboard.json", sb)


BLENDER_EN_FAZLA = 2   # Blender shots per episode (render time)


def make_blender_clips(script, run: Path):
    """Owner, 20 Dec 2026 ("beğendim, bağla"): a scene whose effects include an arrow volley becomes a real 3D
    shot made in Blender from its own painting and depth map. Any failure keeps the 2D arrows; never stops."""
    from media import blender_sahne, laptop
    from media.render import XF
    yerel = not CLOUD or bool(load_json(STATE, {}).get("blender_bulut"))   # cloud: only if `blender-dene` proved it
    laptop_acik = True   # 21 Dec 2026: the owner's RTX 4070 laptop renders the shots; off → local, else 2D arrows
    sbp = run / "storyboard.json"
    sb = load_json(sbp, {})
    yapilan = 0
    for i, s in enumerate(sb.get("scenes", [])):
        if yapilan >= BLENDER_EN_FAZLA or "arrows" not in (s.get("fx") or []) or s.get("clip") or s.get("veo"):
            continue
        img = run / s["image"]
        dep = run / (s["image"].rsplit(".", 1)[0] + "_depth.png")
        if not (img.exists() and dep.exists()):
            continue
        secs = round(s["end"] - s["start"] + 2 * XF + 0.2, 2)
        out = run / f"s{i + 1}_blender.mp4"
        try:
            if not out.exists() and laptop_acik:
                try:
                    laptop.ok_klibi(img, dep, out, secs)
                    log(f"blender çekimi {i + 1} laptopta yapıldı")
                except Exception as e:  # noqa: BLE001
                    laptop_acik = False
                    log(f"laptop çekimi olmadı: {redact(str(e))[:200]}")
            if not out.exists():
                if not yerel:
                    break
                blender_sahne.ok_klibi(img, dep, out, secs)
            s["clip"] = out.name          # played as is: the 2D arrows of this scene are not drawn on top
            yapilan += 1
        except Exception as e:  # noqa: BLE001
            log(f"blender çekimi {i + 1} yapılamadı, 2D oklarla devam: {redact(str(e))[:200]}")
    if yapilan:
        save_json(sbp, sb)
        log(f"blender: {yapilan} aksiyon çekimi videoya kondu")


def cap_new_images(script, limit):
    """Keep at most `limit` new paintings (scene 1 and any live scene always stay); the other scenes become
    close-ups (`reuse`) of the nearest earlier painting, so the budget lasts to the end of the month."""
    scenes = script["scenes"]
    new = [i for i, sc in enumerate(scenes) if sc.get("image_prompt") and not sc.get("reuse")]
    if len(new) <= limit:
        return
    must = {0} | {i for i in new if sc_veo(scenes[i])}
    rest = [i for i in new if i not in must]
    slots = max(0, limit - len(must))
    keep = set(must) | {rest[round(k * (len(rest) - 1) / max(slots - 1, 1))] for k in range(slots)} if slots else set(must)
    close = ("close_in", "close_left", "close_right", "close_rise")
    for i in new:
        if i in keep:
            continue
        src = max(k for k in keep if k < i) if any(k < i for k in keep) else 0
        sc = scenes[i]
        sc.update(reuse=src + 1, image_prompt="", motion=close[i % len(close)])
        sc.pop("image", None)
    log(f"yeni resim {len(new)} -> {len(keep)} (bütçe sınırı {limit})")


def sc_veo(sc):
    return bool(sc.get("veo"))


def resim_dene(yol="sdcpp"):
    """Draw one test picture by the free route `yol` (hf|sdcpp|image) and post it to Telegram (20 Dec 2026)."""
    from media import serbest_resim
    from publish import telegram
    out = RUNS / "resim_dene.png"
    p = (f"{STYLE_PREFIX}Palette: altin_safak. Scene: Inside a large Seljuk sultan's tent near "
         "medieval Konya at golden afternoon, the sultan in a turban seated on cushions seen from behind, an envoy "
         f"kneeling with a sealed scroll, faces not visible, a curved sword and a brass lamp. {FLUX_EDEP}")
    t = time.time()
    getattr(serbest_resim, yol or "sdcpp")(p, out, 123) if (yol or "sdcpp") != "image" else serbest_resim.image(p, out, 123)
    msg = f"🧪 Ücretsiz resim denemesi ({yol}): {time.time() - t:.0f} sn"
    asset_put(out, f"resim_dene_{yol}.png")   # encrypted, for a look from the Mac
    log(msg)
    try:
        telegram.send_photo(out, msg) if hasattr(telegram, "send_photo") else telegram.send_text(msg)
    except Exception as e:  # noqa: BLE001
        log(f"resim-dene telegram: {e}")


FLUX_EDEP = ("Everyone shown wears long, loose, fully covering clothing true to his own people and era "
             "(Byzantines in Byzantine armour and helmets, Turks and Arabs in their own dress), seen from behind or far "
             "away, faces turned away or hidden in shadow. Modest, dignified, historically accurate.")
def blender_dene(sn="2"):
    """Cloud check (20 Dec 2026): can this machine make a Blender arrow shot, and how long does it take?"""
    import numpy as np
    from PIL import Image
    from media import blender_sahne
    d = RUNS / "blender_dene"
    d.mkdir(parents=True, exist_ok=True)
    y = np.linspace(0, 1, 1344)[:, None] * np.ones((1, 768))
    Image.fromarray((np.dstack([200 + 40 * y, 120 + 60 * y, 70 + 40 * y])).astype(np.uint8)).save(d / "r.png")
    Image.fromarray((y * 255).astype(np.uint8)).save(d / "r_depth.png")
    t = time.time()
    try:
        blender_sahne.ok_klibi(d / "r.png", d / "r_depth.png", d / "ok.mp4", float(sn or 2))
        sure = time.time() - t
        st = load_json(STATE, {})
        st["blender_bulut"] = sure < 900 * float(sn or 2) / 2   # usable if a 2 s shot takes under 15 min
        st["blender_bulut_sure"] = round(sure)
        save_json(STATE, st)
        msg = f"🧪 Blender bulutta çalıştı: {float(sn or 2):.0f} sn çekim {sure:.0f} sn sürdü"
    except Exception as e:  # noqa: BLE001
        msg = f"🧪 Blender bulutta olmadı: {redact(str(e))[:300]}"
    log(msg)


SERBEST_RESIM_HAKKI = 12  # 20 Dec 2026: pictures are free now (FLUX.1-schnell, media/serbest_resim.py)


def tekrarlari_ac(script):
    """Scripts written in the budget days show many scenes as close-ups of an earlier picture (`reuse`).
    Pictures are free now: Claude writes a picture of their own for those scenes (never for code-drawn
    map/number scenes, which keep their reuse as the fallback). A failure leaves the close-ups as they were."""
    from agents.llm import run_role
    eksik = [i for i, sc in enumerate(script["scenes"]) if sc.get("reuse") and not sc.get("image_prompt") and not sc.get("kod")]
    bayrakli = [i for i, sc in enumerate(script["scenes"]) if re.search(r"banner|flag|standard|pennant|sancak|bayrak",
                                                                       sc.get("image_prompt", ""), re.I)]
    if not eksik and not bayrakli:   # 20 Dec 2026: banners must be the two warring sides' own, of that era
        return
    gorev = {"palette": script.get("palette", ""), "sahneler": [
        {"no": i + 1, "narration": sc.get("narration", ""), "image_prompt": sc.get("image_prompt", "")}
        for i, sc in enumerate(script["scenes"])]}
    try:
        t = (run_role("resim_tarifci", json.dumps(gorev, ensure_ascii=False), timeout=600) or {}).get("tarifler") or {}
    except Exception as e:  # noqa: BLE001
        log(f"yakın çekimler yeni resme çevrilemedi: {e}")
        return
    n = 0
    for i in range(len(script["scenes"])):
        tarif = (t.get(str(i + 1)) or "").strip()
        if i not in eksik and len(tarif) > 40 and not script["scenes"][i].get("kod"):
            script["scenes"][i]["image_prompt"] = tarif   # detail fix (banners, armour) of an existing picture
            script["scenes"][i].pop("image", None)
            continue
        if i in eksik and len(tarif) > 40:
            sc = script["scenes"][i]
            sc.pop("reuse", None)
            sc.pop("image", None)
            sc["image_prompt"] = tarif
            if str(sc.get("motion", "")).startswith("close"):
                sc["motion"] = ("push_in", "drift", "pan_left", "pan_right")[i % 4]
            n += 1
    log(f"yakın çekim {len(eksik)} sahneden {n} tanesi kendi resmini aldı")


class ResimYok(RuntimeError):
    """No free picture service could draw now (daily quota, outage): not the video's fault."""


PALET_RENK = {   # FLUX paints the palette's name into the picture as text ("ALTIN SAFAK", 23 Dec 2026)
    "altin_safak": "honey gold, amber, ochre and pale cream", "teal_gece": "deep teal shadows with warm amber light",
    "kizil_savas": "deep crimson, rust, dark brown and glowing orange", "karli_mavi": "cool blue, white and soft grey",
    "col_oglesi": "bright sand, ochre, burnt orange and pale sky"}


def renkler(palette):
    return PALET_RENK.get(str(palette).strip(), "warm harmonious earth tones")


def edep(sc):
    """The clothing sentence itself brings people into a scene that should have none."""
    return "A quiet still view of the place itself, historically accurate." if sc.get("insansiz") else FLUX_EDEP


def tarif_yenile(sc, sorunlar, deneme):
    """23 Dec 2026: two whole episodes were lost because scene 1 was redrawn three times from the same prompt
    ("mosque" always came out with a dome and a crescent). A simpler prompt that avoids what went wrong."""
    from agents.llm import run_role
    try:
        c = run_role("resim_yeniden", json.dumps({"narration": sc.get("narration", ""), "image_prompt":
                         sc["image_prompt"], "sorunlar": sorunlar, "deneme": deneme}, ensure_ascii=False),
                         timeout=300)
        yeni = (c.get("image_prompt") or "").strip()
    except Exception as e:  # noqa: BLE001
        log(f"tarif yenilenemedi: {redact(str(e))[:150]}")
        return False
    if len(yeni) < 40:
        return False
    sc["image_prompt"], sc["insansiz"] = yeni, c.get("insan") is False
    return True


def make_images(script, run: Path):
    import zlib
    from agents.llm import run_role
    from media import serbest_resim
    tohum = zlib.crc32(str(run).encode()) % 100000   # one seed per video: its pictures share a look
    palette = script.get("palette", "")
    scenes = script["scenes"]
    for i, sc in enumerate(scenes):
        qa = {}
        reuse = sc.get("reuse")
        if reuse and 1 <= int(reuse) <= i and scenes[int(reuse) - 1].get("image"):
            sc["image"] = scenes[int(reuse) - 1]["image"]  # close-up from an earlier painting, no cost
            continue
        out = run / f"s{i + 1}.png"
        if sc.get("image") == out.name and out.exists():
            continue
        if not sc.get("image_prompt"):
            raise RuntimeError(f"scene {i + 1} has neither image_prompt nor a valid reuse")
        # 20 Dec 2026: FLUX reads rule text literally (a "column of light" and a bare-shouldered woman appeared
        # from SACRED_RULES), so it gets only positive wording; the Claude QA still checks SACRED_RULES
        prompt = f"{STYLE_PREFIX}Colours: {renkler(palette)}. Scene: {sc['image_prompt']}. {edep(sc)}"
        cizildi, son_hata, sorunlar = False, "", []
        yedek = any(scenes[k].get("image") for k in range(i))
        for attempt in range(6 if yedek else 8):  # the first scene has no earlier picture to fall back on
            if attempt and attempt % 2 == 0:      # two refusals of one prompt: write a simpler one, then two more
                if sorunlar and tarif_yenile(sc, sorunlar, attempt // 2):
                    log(f"image {i + 1}: tarif sadeleştirildi")
                    prompt = f"{STYLE_PREFIX}Colours: {renkler(palette)}. Scene: {sc['image_prompt']}. {edep(sc)}"
                    sorunlar = []
            if not cizildi and attempt >= 3:
                continue   # nothing can be drawn at all (quota): no use asking on
            try:
                serbest_resim.image(prompt, out, seed=tohum + i * 101 + attempt * 7)
            except RuntimeError as e:
                log(f"image {i + 1} error: {e}")
                son_hata = str(e)
                prompt += "\nSafe, respectful, no people's faces."
                continue
            cizildi, son_hata = True, ""
            qa = run_role("gorsel_kontrol", json.dumps({"image_path": str(out), "scene": sc}, ensure_ascii=False),
                          tools=("Read",), timeout=300)
            if qa.get("ok"):
                break
            log(f"image {i + 1} QA fail: {qa.get('problems')}")
            sorunlar += [str(x)[:300] for x in qa.get("problems") or []]
            # FLUX takes "no X" as "X": only a fresh seed, no negative fix hints (20 Dec 2026)
        else:
            # a refused picture is NEVER used (sacred-figure rules): the scene becomes a close-up of an earlier
            # approved painting; with none before it the video cannot be made
            out.unlink(missing_ok=True)
            onceki = [k for k in range(i) if scenes[k].get("image") and (run / scenes[k]["image"]).exists()]
            # 23 Dec 2026: an empty quota burned both attempts of a whole series in minutes and it never aired.
            # Wait for the quota; only a video of today/tomorrow goes on with close-ups of what it already has.
            if son_hata and (not onceki or run.parent.name > (now().date() + dt.timedelta(days=1)).isoformat()):
                raise ResimYok(f"image {i + 1}: ücretsiz resim şu an çizilemiyor: {son_hata[:300]}")
            if not onceki:
                raise RuntimeError(f"image {i + 1}: QA bütün denemeleri reddetti")
            sc.update(reuse=onceki[-1] + 1, image_prompt="", motion="close_in")
            sc["image"] = scenes[onceki[-1]]["image"]
            log(f"image {i + 1}: QA hepsini reddetti, sahne {onceki[-1] + 1}. resmin yakın çekimi oldu")
            continue
        sc["image"] = out.name


def make_veo(script, run: Path, part=1, slot="2"):
    if not os.environ.get("GEMINI_CANLI"):   # 20 Dec 2026: paid Gemini video is off (owner: everything free)
        return
    from media import budget, gemini
    if not budget.omni_allowed(part, slot=slot):
        log("canlı sahne atlandı (günde 1: 20:00 serisinin 1. bölümü; bütçe önce resimlere)")
        return
    for i, sc in enumerate(script["scenes"]):
        if sc.get("veo_file") and (run / sc["veo_file"]).exists():
            return
        if sc.get("veo"):
            try:
                gemini.video_from_image(run / sc["image"],
                                        sc.get("veo_prompt", "") + " Keep the exact hand-painted style. "
                                        "No text, no dialogue, no music. Faces never visible.",
                                        run / f"s{i + 1}_veo.mp4")
                sc["veo_file"] = f"s{i + 1}_veo.mp4"
            except Exception as e:
                log(f"veo skipped: {e}")
            return


HONORIFIC = re.compile(r"\s*\((?:r\.?\s*a(?:nh[aü]m?a?)?\.?|k\.?\s*s\.?)\)", re.I)


def spoken(text):
    """Narration as it is read aloud: no "(r.a.)" (owner: it sounds odd in the voice), and "Hz." spelled out
    (the voice engine took the dot as a sentence end: "Hz. / Ömer")."""
    text = re.sub(r"\bHz\.\s*", "Hazreti ", HONORIFIC.sub("", text))
    return re.sub(r"\s{2,}", " ", text).strip()


def tr_upper(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_lower(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def emphasized_text(script):
    """Narration as the voice reads it (owner, 7 Dec 2026: "seste vurgu yok"): the emphasis editor's gold words
    in CAPITALS (eleven_v3 stresses them), and a short '...' pause before the key word of a turning-point scene."""
    parts = []
    for i, sc in enumerate(script["scenes"]):
        t = sc["narration"].strip()
        for k, v in enumerate(sc.get("vurgu") or []):
            m = re.search(re.escape(v), t, re.I) or re.search(re.escape(tr_lower(v)), tr_lower(t))
            if not m:
                continue
            a, b = m.span()
            word = tr_upper(t[a:b])
            pause = "... " if (k == 0 and i > 0 and sc.get("headline")) else ""
            t = (t[:a].rstrip().rstrip(",") + "... " + word + t[b:]) if pause and a else (t[:a] + word + t[b:])
        parts.append(t)
    return spoken(" ".join(parts))


def _plain_words(words, plain_text):
    """Subtitles show the normal spelling: undo the CAPITALS and the added '...' from emphasized_text."""
    key = lambda w: tr_lower(w).strip(".,!?;:'\"“”‘’…()")  # noqa: E731
    orig = {}
    for tok in plain_text.split():
        orig.setdefault(key(tok), tok)
    out = []
    for w in words:
        o = orig.get(key(w["w"]))
        if o and (w["w"] != o) and (w["w"].isupper() or w["w"].endswith("...")):
            w = dict(w, w=o)
        out.append(w)
    return out


def record_voice(script, run: Path):
    """Voice for a script; reuses voice.mp3 recorded earlier (voice bank) when the text is unchanged."""
    from media import voice
    plain = spoken(" ".join(sc["narration"].strip() for sc in script["scenes"]))
    text = emphasized_text(script)
    import shutil
    vj = load_json(run / "voice.json", None)
    raw = run / "voice_raw.mp3"
    pace = f"{voice.tighten.__defaults__[0]}/{voice.tighten.__defaults__[1]}"
    if vj and vj.get("text") == text and (run / "voice.mp3").exists():
        if vj.get("pace") == pace:
            return vj["words"]
        if raw.exists() and vj.get("raw_words"):  # pacing changed: re-tighten from the raw take (free)
            shutil.copy(raw, run / "voice.mp3")
            vj["words"] = voice.tighten(run / "voice.mp3", vj["raw_words"])
        elif not vj.get("tight"):  # old recording (voice bank): keep it as the raw take, tighten once
            shutil.copy(run / "voice.mp3", raw)
            vj["raw_words"] = vj["words"]
            vj["words"] = voice.tighten(run / "voice.mp3", vj["words"])
        else:
            return vj["words"]
        vj.update(tight=True, pace=pace)
        save_json(run / "voice.json", vj)
        return vj["words"]
    raw_words = _plain_words(voice.tts(text, raw, stability=0.0), plain)  # 0.0 = "creative": livelier, owner's pick
    shutil.copy(raw, run / "voice.mp3")
    words = voice.tighten(run / "voice.mp3", raw_words)
    save_json(run / "voice.json", {"text": text, "words": words, "raw_words": raw_words, "made": now().isoformat(),
                                   "tight": True, "pace": pace})
    return words


def add_headlines(script, run: Path):
    """Emphasis editor (prompts/manset.md, 7 Dec 2026): 0-2 gold words per scene and a big headline only on
    the hook and at most two turning points. Owner: "gereksiz vurgudan uzak dur, yerinde vurgu çok etkili"."""
    if all("vurgu" in sc for sc in script["scenes"]):
        return
    from agents.llm import run_role
    try:
        out = run_role("manset", json.dumps({"scenes": [{"narration": spoken(sc["narration"])}
                                                        for sc in script["scenes"]]}, ensure_ascii=False), timeout=600)
        got = out.get("scenes") or out.get("headlines") or []
        for i, (sc, h) in enumerate(zip(script["scenes"], got)):
            sc["vurgu"] = [str(v) for v in (h.get("vurgu") or [])][:2]
            sc["headline"] = h.get("headline", "") or ""
            sc["accent"] = h.get("accent", "gold")
        heads = [i for i, sc in enumerate(script["scenes"]) if sc.get("headline")]
        for i in heads[3:]:  # never more than three big headlines
            script["scenes"][i]["headline"] = ""
        save_json(run / "script.json", script)
    except Exception as e:  # a missing emphasis must never stop a video
        log(f"vurgu editörü başarısız: {e}")


# 20 Dec 2026 (owner: "ok yağıyor dediğinde yukarıdan ok gelse, biraz daha animasyon"): the narration
# switches on the matching moving effect by itself, on top of what the scriptwriter chose
FX_KELIME = (
    ("arrows", r"\bok(lar|ları|larla|ların|çu|çular|çuları|çulara|\s+yağmuru)\b|\bok\s+at|\barrows?\b|\barchers?\b"),
    ("embers", r"\b(ateş|yangın|alev|yak(ıl|tı|ıyor|ar)|yan(ıyor|dı|gın)|meşale|kıvılcım|fire|flames?|burning|torch)"),
    ("dust", r"\b(hücum|atlı|süvari|toz|dörtnala|akın|charge|cavalry|galloping|dust)"),
    ("rain", r"\b(yağmur|sağanak|rain|storm)"),
    ("snow", r"\b(kar\s+yağ|karlı|tipi|snow|blizzard)"),
)


def fx_ekle(sc):
    """The scene's effects plus the ones its own words call for (at most 3 in all)."""
    metin = (sc.get("narration", "") + " " + sc.get("image_prompt", "")).lower()
    fx = list(sc.get("fx") or [])
    for ad, desen in FX_KELIME:
        if ad not in fx and re.search(desen, metin):
            fx.append(ad)
    if "arrows" in fx:   # the arrows are the point of such a scene: never cut them off
        fx = ["arrows"] + [f for f in fx if f != "arrows"]
    return fx[:3]


HAREKET_SINIR = {"dalga": 9, "ates": 8}   # biggest bend in pixels of a 768-wide picture
KUTSAL_RESIM = re.compile(r"kaaba|ka'ba|mosque|masjid|quran|qur'an|column of (soft )?light|sacred|companion", re.I)


def hareket_temizle(bolgeler):
    """Only safe, small regions reach the renderer (24 Dec 2026): a wrong region would tear the picture."""
    def nokta(p):
        return (isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p)
                and all(-0.05 <= v <= 1.05 for v in p))
    out = []
    for b in bolgeler if isinstance(bolgeler, list) else []:
        if not isinstance(b, dict):
            continue
        tip, yer = b.get("tip"), b.get("yer")
        if tip == "parla":
            out.append({"tip": "parla", "guc": 0.35})
            continue
        if not (isinstance(yer, list) and 3 <= len(yer) <= 12 and all(nokta(p) for p in yer)):
            continue
        en = max(p[0] for p in yer) - min(p[0] for p in yer)
        boy = max(p[1] for p in yer) - min(p[1] for p in yer)
        if tip == "dalga" and nokta(b.get("bag")) and en * boy <= 0.30:
            out.append({"tip": tip, "yer": yer, "bag": b["bag"], "genlik": HAREKET_SINIR[tip], "sure": 2.0,
                        "yol": [4, 3], "yon": [0.6, 0.6]})
        elif tip == "ates" and en * boy <= 0.12:
            out.append({"tip": tip, "yer": yer, "genlik": HAREKET_SINIR[tip], "hale": 50, "yumusak": 5})
        elif tip == "akis" and en * boy <= 0.55:
            h = b.get("hiz") if isinstance(b.get("hiz"), list) and len(b["hiz"]) == 2 else [6, 0]
            try:
                h = [max(-8.0, min(8.0, float(v))) for v in h]
            except (TypeError, ValueError):
                h = [6, 0]
            out.append({"tip": tip, "yer": yer, "hiz": h, "sure": 6, "yumusak": 14})
    return out[:3]


def ic_hareket(script, run: Path):
    """What moves inside each painting (cloth, flame, clouds), chosen by looking at it; kept in ic_hareket.json.
    The style of the İbrahim Yınal video (owner, 24 Dec 2026). A failure leaves that picture still."""
    from concurrent.futures import ThreadPoolExecutor
    from agents.llm import run_role
    yol = run / "ic_hareket.json"
    kayit = load_json(yol, {})
    tarif = {}
    for sc in script["scenes"]:
        if sc.get("image") and (sc["image"] not in tarif or sc.get("image_prompt")):
            tarif[sc["image"]] = sc

    def bak(ad):
        sc, img = tarif[ad], run / ad
        if not img.exists() or KUTSAL_RESIM.search(sc.get("image_prompt", "")):
            return ad, None, []
        im = f"{img.stat().st_size}"
        if (kayit.get(ad) or {}).get("resim") == im:
            return ad, im, kayit[ad]["bolgeler"]
        try:
            c = run_role("hareket", json.dumps({"image_path": str(img), "narration": sc.get("narration", "")},
                                               ensure_ascii=False), tools=("Read",), timeout=240)
            return ad, im, hareket_temizle(c.get("bolgeler"))
        except Exception as e:  # noqa: BLE001
            log(f"sahne içi hareket seçilemedi {ad}: {redact(str(e))[:150]}")
            return ad, None, []
    with ThreadPoolExecutor(3) as ex:
        sonuc = list(ex.map(bak, tarif))
    save_json(yol, {ad: {"resim": im, "bolgeler": b} for ad, im, b in sonuc if im})
    log(f"sahne içi hareket: {sum(1 for _, _, b in sonuc if b)}/{len(sonuc)} resim")
    return {ad: b for ad, _, b in sonuc if b}


def cumle_bul(cumle, words):
    """(start, end) of a sentence in the spoken words (voice time), or None."""
    duz = lambda s: re.sub(r"\W", "", s.replace("I", "ı").replace("İ", "i").lower())  # noqa: E731
    ara = [duz(w) for w in re.sub(r"\[[^\]]*\]", " ", cumle or "").split() if duz(w)]
    hep = [duz(w["w"]) for w in words]
    for i in range(len(hep) - len(ara) + 1 if ara else 0):
        if hep[i:i + len(ara)] == ara:
            return words[i]["s"], words[i + len(ara) - 1]["e"]
    return None


def donus_sus(script, sb, music):
    """The music holds its breath around the turning sentence (script "donus"), as in the İbrahim Yınal video."""
    if not music:
        return music
    music = {k: v for k, v in music.items() if k != "sus"}
    yer = cumle_bul(script.get("donus"), sb["words"])
    if yer and yer[1] - yer[0] <= 6:
        off = sb.get("offset", 0.4)
        music["sus"] = [[round(max(0, yer[0] + off - 0.7), 2), round(yer[1] + off, 2)]]
    return music


def siradaki_not(run: Path):
    """End card of a one-part video: a concrete reason to follow, the next planned story (27 Dec 2026). "yakında",
    not "yarın": the same picture goes to YouTube and Facebook on other days. "" = the usual line."""
    from media import render
    gun = run.parent.name
    sonra = sorted((s["date"], s["series_title"]) for s in load_json(PLAN, {"slots": []})["slots"] if s["date"] > gun)
    if not sonra:
        return ""
    for metin in (f"takip et • yakında: {sonra[0][1]}", f"yakında: {sonra[0][1]}"):
        if render.FONT_B.getlength(metin) <= render.W - 90:
            return metin
    return ""


def build_storyboard(script, run: Path):
    from media import voice
    add_headlines(script, run)
    texts = [sc["narration"].strip() for sc in script["scenes"]]
    words = record_voice(script, run)
    counts = [len([w for w in re.sub(r"\[[^\]]*\]", " ", t).split() if re.search(r"\w", w)]) for t in texts]
    off, scenes, idx = 0.4, [], 0
    for i, (sc, n) in enumerate(zip(script["scenes"], counts)):
        start = 0.0 if i == 0 else off + words[min(idx, len(words) - 1)]["s"] - 0.15
        idx += n
        scenes.append({"image": sc["image"], "veo": sc.get("veo_file"), "start": round(start, 2),
                       "motion": sc.get("motion", "drift"), "focus": sc.get("focus", [0.5, 0.5]),
                       "fx": fx_ekle(sc), "lights": sc.get("lights", []),
                       "headline": sc.get("headline", ""), "accent": sc.get("accent", "gold"), "vurgu": sc.get("vurgu", []),
                       "trans": sc.get("trans")})
    for a, b in zip(scenes, scenes[1:]):
        a["end"] = b["start"]
    scenes[-1]["end"] = off + words[-1]["e"] + 1.6
    m = re.match(r"BÖLÜM (\d+)/(\d+)", script.get("badge") or "")
    end_note = ""
    if m and int(m.group(1)) < int(m.group(2)):
        end_note = f"▶ {int(m.group(1)) + 1}. BÖLÜM PROFİLDE"
    elif m and int(m.group(2)) > 1:
        end_note = "serinin tamamı profilde"
    else:
        end_note = siradaki_not(run)
    sb = {"title": script["title"][:24], "badge": script.get("badge", ""), "audio": "voice.mp3", "end_note": end_note,
          "offset": off, "tail": 1.6, "words": words, "scenes": scenes, "giris_hizli": True}
    if script.get("_kural") == SCRIPT_RULES:   # İbrahim Yınal style (owner, 24 Dec 2026)
        hareket = ic_hareket(script, run)
        donus = cumle_bul(script.get("donus"), words)
        for i, s in enumerate(scenes):
            if s["image"] in hareket and not s.get("veo"):
                s["canlandir"] = hareket[s["image"]]
            # hard cut into action and into the turning sentence; soft change elsewhere
            s["kes"] = i > 0 and (bool({"dust", "arrows"} & set(s["fx"]))
                                  or bool(donus and s["start"] <= donus[0] + off < s["end"]))
    save_json(run / "storyboard.json", sb)
    return sb


def auto_checks(video: Path):
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height",
                                       "-of", "json", str(video)], capture_output=True, text=True).stdout)
    dur = float(probe["format"]["duration"])
    w, h = probe["streams"][0]["width"], probe["streams"][0]["height"]
    ebu = subprocess.run(["ffmpeg", "-i", str(video), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", ebu)
    lufs = float(m[-1]) if m else -99
    problems = []
    if not 25 <= dur <= 135:  # 14 Dec 2026: one complete event per video may run ~130 s; story-led length (research 6 Dec 2026: top history reels run 70-110 s)
        problems.append(f"süre {dur:.1f}s")
    if (w, h) not in ((1080, 1920), (720, 1280)):  # 720p = the Instagram upload copy (remixes in the cloud)
        problems.append(f"boyut {w}x{h}")
    if not -18 <= lufs <= -12:
        problems.append(f"ses {lufs} LUFS")
    return {"duration": round(dur, 1), "lufs": lufs, "problems": problems}


SCRIPT_RULES = "2026-12-24-yinal"   # narration rules version: scripts written under older rules are rewritten


UZUN_KELIME = 185   # episodes are 120–165 words (18 Dec 2026)


def get_script(sp, run: Path, force=False, uzun_kalsin=False):
    """Existing script for this plan slot, or a new one (then old images/clips/voice are dropped)."""
    key = f"{sp['series_id']}-{sp['part']}"
    old = load_json(run / "script.json", None)
    uzun = old and not uzun_kalsin and len(" ".join(sc.get("narration") or "" for sc in old.get("scenes", [])).split()) > UZUN_KELIME
    if uzun:   # written for the old single-video trial: Instagram would cut it in two, and part 1 told the whole story
        log(f"eski uzun senaryo yeniden yazılıyor: {key}")
    # uzun_kalsin = a finished video is only rendered again: its own script stays, whatever the rules are now
    if old and not force and not uzun and old.get("_plan_key") == key and (uzun_kalsin or old.get("_kural") == SCRIPT_RULES):
        log("reusing existing script")
        return old
    series = load_json(SERIES, {})
    s = series.get(sp["series_id"], {})
    prev = (s.get("summaries", {}).get(str(sp["part"] - 1))
            or s.get("drafts", {}).get(str(sp["part"] - 1), ""))
    script = write_script(sp, prev)
    script["_plan_key"] = key
    script["_kural"] = SCRIPT_RULES
    script["_kod_butce"] = True
    for pat in ("s*.png", "s*_veo.mp4", "s*_kod.*", "voice.mp3", "voice.json"):
        for f in run.glob(pat):
            f.unlink()
    save_json(run / "script.json", script)
    series = load_json(SERIES, {})
    if sp["series_id"] in series:  # draft summary so later parts can be written before this one airs
        series[sp["series_id"]].setdefault("drafts", {})[str(sp["part"])] = script.get("summary", "")
        save_json(SERIES, series)
    return script


def item_id_for(date: dt.date, slot: str) -> str:
    """Queue id for a plan slot: date-slot, plus "b" while another video (a shifted date/slot) already owns it.
    The production guard, image backup and the record all use this id (9 Dec 2026: a new 20:00 series was
    blocked by the old attempt counter of a video that had once been planned in that slot)."""
    iid = f"{date.isoformat()}-{slot}"
    q = load_json(QUEUE, [])
    while any(i["id"] == iid and (i["date"], i["slot"]) != (date.isoformat(), slot) for i in q):
        iid += "b"
    return iid


def gorsel_paketle(item_id, run: Path):
    """Store the scene pictures and the script as one release asset; returns its name."""
    import tarfile
    tar = run / f"{item_id}_gorseller.tar"
    with tarfile.open(tar, "w") as tf:
        for f in (sorted(run.glob("s*.png")) + sorted(run.glob("s*_veo.mp4")) + sorted(run.glob("s*_kod.*"))
                  + [run / "script.json"]):
            tf.add(f, arcname=f.name)
    asset_put(tar, tar.name)
    return tar.name


def gorsel_sakla(item_id, run: Path):
    """A production stopped by an empty picture quota: its finished pictures survive the cloud runner."""
    if not CLOUD or not list(run.glob("s*.png")):
        return
    try:
        log(f"yarım kalan resimler saklandı: {gorsel_paketle(item_id, run)} ({len(list(run.glob('s*.png')))} dosya)")
    except Exception as e:  # noqa: BLE001
        log(f"yarım resimler saklanamadı {item_id}: {redact(str(e))[:200]}")


def restore_images(item_id, run: Path):
    """A video made before but whose record was lost (8 Dec 2026: a cloud run made 4 videos, then could not
    save the queue) is made again from its stored pictures (`{id}_gorseller.tar`): no new Gemini images."""
    if list(run.glob("s*.png")) or shutil.which("gh") is None:
        return
    name = f"{item_id}_gorseller.tar"
    try:
        r = _gh("download", ASSET_TAG, "-p", name, "-D", str(run), "--clobber", check=False)
        tar = run / name
        if r.returncode != 0 or not tar.exists():
            return
        import tarfile
        anlat = lambda d: [sc.get("narration") for sc in (d or {}).get("scenes", [])]   # noqa: E731
        simdiki = load_json(run / "script.json", None)
        with tarfile.open(tar) as tf:
            tf.extractall(run, filter="data")
        tar.unlink()
        if simdiki and anlat(simdiki) != anlat(load_json(run / "script.json", None)):
            # the story was rewritten after these pictures were stored (24 Dec IV. Murad 1/2): they do not fit it
            for f in run.glob("s*.png"):
                f.unlink()
            save_json(run / "script.json", simdiki)
            log(f"yedek görseller eski metne ait, kullanılmadı: {name}")
            return
        for f in run.glob("s*_kod.*"):  # code scenes are re-drawn with the current map/card look
            f.unlink()
        log(f"görseller yedekten alındı: {name}")
    except Exception as e:  # noqa: BLE001
        log(f"görsel yedeği alınamadı ({name}): {e}")


def tekrar_sayisi(script):
    """How many painted scenes only repeat an earlier scene's picture."""
    r = [sc.get("image") for sc in script["scenes"] if not sc.get("kod")]
    return len(r) - len(set(r))


def produce_one(date: dt.date, slot: str, test=False, item_id=None, koru=False):
    from media.render import render
    sp = slot_plan(date, slot)
    run = RUNS / date.isoformat() / f"slot{slot}"
    run.mkdir(parents=True, exist_ok=True)
    series = load_json(SERIES, {})
    log(f"produce {date} slot{slot}: {sp['series_title']} {sp['part']}/{sp['parts']}")
    eski_tekrar = tekrar_sayisi(load_json(run / "script.json", {"scenes": []})) if koru else 0
    if koru or not item_id:
        restore_images(item_id or item_id_for(date, slot), run)
    script = get_script(sp, run, force=bool(item_id) and not koru, uzun_kalsin=bool(koru))
    if koru:   # same script and voice; only the scenes that repeat an earlier picture get their own
        for sc in script["scenes"] if koru is True else ():
            if sc.get("reuse") and not sc.get("kod"):
                sc.pop("image", None)
    script["badge"] = f"BÖLÜM {sp['part']}/{sp['parts']}" if sp["parts"] > 1 else ""
    prepare_kod(script)
    save_json(run / "script.json", script)
    if not all((run / sc.get("image", "_")).exists() for sc in script["scenes"]):
        limit = SERBEST_RESIM_HAKKI
        if script.get("_kod_butce"):  # new scripts: a map / number card takes one painting's place (7 Dec 2026)
            limit = max(2, limit - sum(1 for sc in script["scenes"] if sc.get("kod")))
        tekrarlari_ac(script)   # free pictures: every scene gets its own (20 Dec 2026)
        cap_new_images(script, limit)
        save_json(run / "script.json", script)
        try:
            make_images(script, run)
        except ResimYok:   # keep what was drawn: the next try goes on from there (24 Dec 2026)
            save_json(run / "script.json", script)
            gorsel_sakla(item_id or item_id_for(date, slot), run)
            raise
    if koru is True and tekrar_sayisi(script) >= eski_tekrar:
        raise RuntimeError("yeni resim çizilemedi, eski video duruyor")
    make_veo(script, run, part=sp["part"], slot=slot)
    save_json(run / "script.json", script)
    sb = build_storyboard(script, run)
    make_kod_clips(script, sb, run)
    try:  # living paintings (owner, 10 Dec 2026): depth maps, then what moves in each scene
        from media import canli, derinlik
        derinlik.hazirla(run, log=log)
        sbp = run / "storyboard.json"
        sbj = load_json(sbp, {})
        prompts = {sc.get("image"): sc.get("image_prompt", "") for sc in script["scenes"] if sc.get("image_prompt")}
        yer = load_json(run / "canli_yer.json", {})
        sbj["canli"] = {str(k): v for k, v in canli.auto(sbj, run, prompts, yer).items()}
        save_json(run / "canli_yer.json", yer)
        save_json(sbp, sbj)
        log(f"canlı resim: {len(sbj['canli'])} sahne, "
            f"{sum(1 for v in sbj['canli'].values() if 'kervan' in v or 'gemi' in v)} kervan/gemi")
    except Exception as e:  # noqa: BLE001  a video must never stop for this
        log(f"canlı resim atlandı: {e}")
    make_blender_clips(script, run)   # 20 Dec 2026: arrow volleys as real Blender shots (fallback: 2D arrows)
    video = run / "reel.mp4"
    voice_only = run / "reel_voice.mp4"
    render(run / "storyboard.json", voice_only)
    cover_ms = None
    try:  # cover: series title + part badge on the opening frames; Instagram takes it via thumb_offset
        from media import cover
        cover.stamp(voice_only, cover.make_for(voice_only, sp["series_title"], sp["part"], sp["parts"],
                                               script.get("title", "")))
        cover_ms = cover.COVER_MS
    except Exception as e:  # a cover must never stop a video
        log(f"cover failed: {e}")
    from media import mix
    recent = [h.get("music_id") for h in load_json(HISTORY, [])[-8:]]
    music = series_music(sp) or mix.pick(script.get("mood", "huzun"), recent=recent)
    for _ in range(4):  # owner, 10 Dec 2026: never a sung part (any language) under the narration
        if not music or music.get("soz_izin") or not mix.soz_var(music):   # soz_izin: owner kept this zikir
            break
        log(f"müzik sözlü çıktı, başka parça seçiliyor: {music.get('title')}")
        music = mix.pick(script.get("mood", "huzun"), exclude=(music["audio_id"],), recent=recent)
    sfx_ev = None
    try:  # headline swoosh, climax drum hit, soft ambience (owner, 10 Dec 2026)
        from media import sfx
        sfx_ev = sfx.events(run / "storyboard.json", " ".join(
            sc.get("image_prompt", "") + " " + sc.get("narration", "") for sc in script["scenes"]))
    except Exception as e:  # noqa: BLE001  effects must never stop a video
        log(f"sfx failed: {e}")
    music = donus_sus(script, sb, music)
    if music:
        mix.mix(voice_only, music, video, sfx=sfx_ev)
        music = dict(music, embedded=True)
    else:
        import shutil
        shutil.copy(voice_only, video)
    chk = auto_checks(video)
    if chk["problems"]:
        log(f"auto-check problems: {chk['problems']}")
    caption = script["caption"]
    if sp["parts"] > 1:  # the parts air the same evening: send viewers to the profile for the rest
        lead = (f"▶ {sp['part'] + 1}. bölüm profilde 👆" if sp["part"] < sp["parts"]
                else f"◀ Önceki bölüm{'ler' if sp['parts'] > 2 else ''} profilde 👆")
        if not caption.startswith(("▶", "◀")):
            caption = lead + "\n\n" + caption
    if "yapay zek" not in caption.lower():
        caption += "\n\nYapay zekâ ile görselleştirilmiştir."
    if not item_id:  # ids are date-slot; never take over another video's record (dates were shifted once)
        item_id = item_id_for(date, slot)
    saat = bolum_zamani({"date": date.isoformat(), "slot": slot, "test": test}).strftime("%H:%M")
    item = {"id": item_id, "date": date.isoformat(), "slot": slot,
            "publish_at": f"{date.isoformat()} {saat}", "slot_label": ("🧪 TEST · " if test else "") +
            f"{date:%d.%m} {saat}", "title": f"{sp['series_title']} {sp['part']}/{sp['parts']}",
            "series_id": sp["series_id"], "part": sp["part"], "parts": sp["parts"], "video": str(video),
            "caption": caption,
            "music": music, "sfx": sfx_ev, "state": "produced", "test": test, "checks": chk, "plan": sp, "cover_ms": cover_ms,
            "script_meta": {k: script.get(k) for k in ("hook_type", "structure", "palette", "mood", "title", "summary")}}
    item["video"] = str(video.relative_to(ROOT))
    if CLOUD:  # the runner is thrown away: keep the upload copy (and the narration-only copy) for later runs
        from publish import instagram
        item["video_asset"] = f"{item['id']}.mp4"
        asset_put(instagram.hd_kopya(video), item["video_asset"])
        asset_put(instagram.hd_kopya(voice_only), f"{item['id']}_voice.mp4")
        try:  # keep the scene pictures too: a later narration fix can re-render without new images
            item["images_asset"] = gorsel_paketle(item["id"], run)
        except Exception as e:  # noqa: BLE001
            log(f"görseller saklanamadı: {e}")
    q = [i for i in load_json(QUEUE, []) if i["id"] != item["id"]]
    q.append(item)
    save_json(QUEUE, q)
    return item


# ------------------------------------------------------------------ re-production guard (8 Dec 2026)
# A cloud run made the 9 Dec videos, could not save the queue, and every later run made them again and sent
# new previews (Yavuz 3 times). Rules: at most MAX_DENEME automatic attempts per video, then one Telegram alarm
# and stop; one producer per video at a time (cloud or Mac); a stored video whose record was lost is repaired
# from its stored record, never re-made; a second preview only when the owner asked (redo / music).
URETIM = DATA / "uretim.json"
MAX_DENEME = 2
KOTA_HAKKI = 8   # each wait is 2 h or more and the finished pictures are kept, so this is not a loop
KILIT_SAAT = 3


def _veri(cmd):
    """Share the attempt counter / lock with the other side (cloud <-> Mac) right away."""
    if os.environ.get("HUZUR_NO_SYNC"):
        return
    try:
        from tools import veri_esitle
        veri_esitle.pull() if cmd == "pull" else veri_esitle.push("üretim kaydı")
    except Exception as e:  # noqa: BLE001
        log(f"üretim kaydı eşitlenemedi ({cmd}): {e}")


def _uretim_yaz(item_id, **kw):
    u = load_json(URETIM, {})
    r = dict(u.get(item_id, {}), **kw, guncel=now().isoformat())
    u[item_id] = {k: v for k, v in r.items() if v is not None}
    save_json(URETIM, u)
    return u[item_id]


def _assets():
    if shutil.which("gh") is None:
        return set()
    r = _gh("view", ASSET_TAG, "--json", "assets", "-q", ".assets[].name", check=False)
    return set(r.stdout.split()) if r.returncode == 0 else set()


def kayit_sakla(item):
    """A copy of the queue record next to the video asset: a lost queue is repaired from it."""
    if not CLOUD:
        return
    try:
        p = RUNS / item["date"] / f"slot{item['slot']}" / f"{item['id']}_kayit.json"
        save_json(p, item)
        asset_put(p, p.name)
    except Exception as e:  # noqa: BLE001
        log(f"kayıt saklanamadı {item['id']}: {e}")


def kayit_onar(item_id, have=None):
    """The video exists as an asset but the queue lost its record: put the stored record back (no new video,
    no new preview). Returns the item, or None if there is no stored record (then a person must look)."""
    import tempfile
    have = _assets() if have is None else have
    name = f"{item_id}_kayit.json"
    if name not in have:
        return None
    with tempfile.TemporaryDirectory() as t:
        if _gh("download", ASSET_TAG, "-p", name, "-D", t, "--clobber", check=False).returncode != 0:
            return None
        item = json.loads((Path(t) / name).read_text())
    if item.get("state") in ("approved", "published"):  # the copy may be older than a publish: never post twice
        item["state"] = "held"
        notify(f"🛠 {item_id} kaydı yedekten onarıldı ve bekletildi (çift yayın olmasın). Elle kontrol edilmeli.")
    q = load_json(QUEUE, [])
    if not any(i["id"] == item_id for i in q):
        q.append(item)
        save_json(QUEUE, q)
    log(f"kayıt asset'ten onarıldı: {item_id} ({item.get('state')})")
    return item


def uretim_engeli(item_id, elle=False):
    """Why this video must not be made now (None = may be made). No side effects."""
    r = load_json(URETIM, {}).get(item_id, {})
    at = r.get("uretiliyor_at")
    if at and now() - dt.datetime.fromisoformat(at) < dt.timedelta(hours=KILIT_SAAT):
        return f"başka bir yerde üretiliyor ({at[:16]})"
    if not elle and r.get("bekle_kadar", "") > now().isoformat():
        return f"ücretsiz resim kotası bekleniyor ({r['bekle_kadar'][:16]})"
    # attempts lost to an empty picture quota do not count (at most KOTA_HAKKI of them, so never a loop)
    hak = MAX_DENEME + min(r.get("kota", 0), KOTA_HAKKI)
    if not elle and r.get("deneme", 0) >= hak:
        return f"deneme sınırı doldu ({r['deneme']}/{hak})"
    return None


def uretim_baslat(item_id, elle=False):
    """Take the lock and count the attempt (shared with the other side first). None = go; else the reason."""
    _veri("pull")
    neden = uretim_engeli(item_id, elle)
    if neden:
        log(f"üretim atlandı {item_id}: {neden}")
        return neden
    r = load_json(URETIM, {}).get(item_id, {})
    _uretim_yaz(item_id, deneme=r.get("deneme", 0) + 1, uretiliyor_at=now().isoformat(), uyari=None if elle else r.get("uyari"))
    _veri("push")
    return None


def uretim_kota(item_id, hata):
    """The free picture quota was empty: free the lock and wait until it resets (03:00 TR), at most KOTA_HAKKI times."""
    r = load_json(URETIM, {}).get(item_id, {})
    if r.get("kota", 0) >= KOTA_HAKKI:
        uretim_bitti(item_id, False, hata)
        return
    t = now()
    acilis = t.replace(hour=3, minute=10, second=0, microsecond=0)
    if acilis <= t:
        acilis += dt.timedelta(days=1)
    if item_id[:10] <= acilis.date().isoformat():   # airs before or on that day: look again soon, not tomorrow
        acilis = min(acilis, t + dt.timedelta(hours=2))
    _uretim_yaz(item_id, uretiliyor_at=None, bitti_at=None, kota=r.get("kota", 0) + 1, bekle_kadar=acilis.isoformat())
    log(f"üretim beklemede {item_id}: resim kotası boş, {acilis:%d.%m %H:%M} sonrası yeniden denenecek")


def uretim_bitti(item_id, ok, hata=""):
    r = _uretim_yaz(item_id, uretiliyor_at=None, bitti_at=now().isoformat() if ok else None)
    if ok:
        return
    hak = MAX_DENEME + min(r.get("kota", 0), KOTA_HAKKI)
    if r.get("deneme", 0) >= hak and not r.get("uyari"):
        _uretim_yaz(item_id, uyari=now().isoformat())
        notify(f"🛑 {item_id} üretilemedi ({r['deneme']} deneme), elle bakılmalı. Kendiliğinden bir daha "
               f"denenmeyecek.\nSon hata: {redact(hata)[:250]}")
    elif r.get("deneme", 0) < hak:
        notify(f"⚠️ {item_id} üretilemedi (deneme {r.get('deneme', 0)}/{hak}): {redact(hata)[:250]}\n"
               "Bir sonraki çalışmada bir kez daha denenecek.")


OTO_ONAY_BITIS = "2027-01-15T23:59"   # owner, 15 Dec 2026: "1 ay boyunca onaylama işini sana veriyorum"


def oto_onay(item):
    """Until OTO_ONAY_BITIS a new video is approved by itself when the automatic checks found nothing (length,
    loudness). The owner still gets the preview and can cancel it with ❌ until it airs. Never for a video whose
    day has already passed (it would air at an odd hour) and never when a check failed."""
    if now().isoformat() >= OTO_ONAY_BITIS or item.get("state") not in ("sent", "produced"):
        return item
    sorun = (item.get("checks") or {}).get("problems") or []
    if item.get("date", "") < now().date().isoformat():
        return item
    try:
        from publish import telegram
        if sorun:
            telegram._update_caption(item, "⚠️ Otomatik onaylanmadı: " + "; ".join(sorun)[:200])
            return item
        if load_json(STATE, {}).get("ucretsiz_resim_onayi") is not True:
            # 20 Dec 2026, owner: "örnek videoyu göreyim": new free (FLUX) pictures wait for the owner's own
            # approval until they say the look is fine (then state.ucretsiz_resim_onayi = true)
            telegram._update_caption(item, "🆕 Yeni ücretsiz resimlerle yapıldı. Beğenirsen ✅ Onayla'ya bas; "
                                           "onaylamazsan yayınlanmaz.")
            log(f"otomatik onay bekletildi (yeni resim düzeni, kullanıcı görecek): {item['id']}")
            return item
        item["state"], item["oto_onay"] = "approved", now().isoformat()
        telegram._update_caption(item, f"🤖 Otomatik onaylandı — {item['publish_at']} yayında. İstemezsen ❌ İptal'e bas.")
        log(f"otomatik onay: {item['id']}")
    except Exception as e:  # noqa: BLE001  the approval itself still stands
        log(f"otomatik onay notu yazılamadı {item['id']}: {e}")
    return item


def produce(date: dt.date, slots=("1", "2"), test=False, elle=False):
    from publish import telegram
    for slot in slots:
        iid = item_id_for(date, slot)
        if not test and uretim_baslat(iid, elle=elle):
            continue
        try:
            item = produce_one(date, slot, test=test)
            prev = load_json(URETIM, {}).get(item["id"], {}).get("onizleme_msg")
            if prev and not test:  # a preview already went out: no second one unless the owner asks
                item["tg_message_id"], item["state"] = prev, "sent"
                log(f"önizleme zaten gönderilmişti, yenisi gönderilmedi: {item['id']}")
            else:
                item = telegram.send_for_approval(item)
                if not test:
                    _uretim_yaz(item["id"], onizleme_msg=item["tg_message_id"])
            if not test:
                item = oto_onay(item)
            q = load_json(QUEUE, [])
            for i, x in enumerate(q):
                if x["id"] == item["id"]:
                    q[i] = item
            save_json(QUEUE, q)
            kayit_sakla(item)
            log(f"sent for approval: {item['id']}")
            if not test:
                uretim_bitti(iid, True)
        except Exception as e:
            log(f"produce slot{slot} FAILED: {e}\n{traceback.format_exc()[-1500:]}")
            if test:
                notify(f"⚠️ test videosu üretilemedi: {redact(str(e))[:300]}")
            elif isinstance(e, ResimYok):
                uretim_kota(iid, str(e))
            else:
                uretim_bitti(iid, False, str(e))


# ------------------------------------------------------------------ publishing
def yayin_baskasinda(date, slot):
    """A watcher run (bekle) owns this slot's publishing: other runs must not post it too (10 Dec 2026)."""
    key = f"yayin-{(date or now().date()).isoformat()}-{block(slot)}"
    if os.environ.get("HUZUR_BEKCI") == key:
        return False
    at = load_json(URETIM, {}).get(key, {}).get("uretiliyor_at")
    return bool(at) and now() - dt.datetime.fromisoformat(at) < dt.timedelta(minutes=40)


def publish_slot(slot: str, date: dt.date | None = None):
    if yayin_baskasinda(date, slot):
        log(f"publish slot{slot}: bekçi çalıştırması yayınlıyor, atlandı")
        return
    fh = _lock(DATA / ".publish.lock")  # never two uploads of the same video at once (tick + manual)
    if not fh:
        log("publish already running")
        return
    try:
        _publish_slot(slot, date)
    finally:
        fh.close()


# ------------------------------------------------------------------ on-time publishing (10 Dec 2026)
# GitHub runs our cron triggers only 2-3 times a day, at random times, and Instagram's upload server often drops
# files. So a "bekle" run is dispatched up to 4 h ahead: it uploads the videos ~50 min early, publishes at the
# minute, and starts the watcher for the next slot. It holds a lock in data/uretim.json ("yayin-DATE-BLOCK").
BEKCI_ONCE_DK = 50
ARALIKLI_BASLANGIC = "2026-12-24"   # from this day the parts of a series air apart
ARALIK_DK = 60                      # parts at 19:00, 20:00, 21:00 … (owner, 24 Dec 2026)
OLU_DURUM = ("rejected", "obsolete_old_style")
BEKCI_ILERI_SAAT = 4     # the watcher starts waiting actively this many hours before its slot
BEKCI_ZINCIR_SAAT = 26   # but it is started (and sleeps / hands over) up to this far ahead: a chain, not cron


def _bolum_no(slot):
    return int(str(slot).partition("p")[2] or 1)


def bolum_sayisi(date_s, blk):
    """How many parts air in this block that day (plan and queue; cancelled videos do not count)."""
    kuyruk = [j for j in load_json(QUEUE, []) if j["date"] == date_s and block(j["slot"]) == blk and not j.get("test")]
    iptal = {str(j["slot"]) for j in kuyruk if j["state"] in OLU_DURUM}
    canli = {str(j["slot"]) for j in kuyruk if j["state"] not in OLU_DURUM}
    slotlar = canli | {x for x in planned_slots(date_s) if block(x) == blk and x not in iptal}
    return max([_bolum_no(x) for x in slotlar], default=1)


def _slot_dt(date, blk):
    """First publish minute of a day's block: 18:30 for a single video, 19:00 when the story is split."""
    saat = slot_time(blk)
    if blk == ANA_BLOK_SLOT and (date.isoformat() < ARALIKLI_BASLANGIC or bolum_sayisi(date.isoformat(), blk) > 1):
        saat = SERI_ILK
    hh, mm = map(int, saat.split(":"))
    return dt.datetime.combine(date, dt.time(hh, mm), tzinfo=TZI)


def bolum_zamani(i):
    """When this video airs. Owner, 24 Dec 2026: a single video at 18:30; the parts of a split story one hour apart
    (19:00, 20:00, 21:00 …), never together (in 8 of 14 two-part series one part got almost no views)."""
    date = dt.date.fromisoformat(i["date"])
    at = _slot_dt(date, block(i["slot"]))
    if i["date"] < ARALIKLI_BASLANGIC or i.get("test"):
        return at
    return at + dt.timedelta(minutes=ARALIK_DK * (_bolum_no(i["slot"]) - 1))


def _bekci_ogeleri(date, blk):
    q = load_json(QUEUE, [])
    return sorted((i for i in q if i["date"] == date.isoformat() and block(i["slot"]) == blk and not i.get("test")
                   and i["state"] in ("approved", "sent", "produced")), key=lambda i: int(i.get("part") or 1))


ANA_BLOK_SLOT = "1"
IS_SURESI = dt.timedelta(hours=5, minutes=10)   # GitHub kills a job at 6 h (our timeout 350 min): hand over before


def _devret(komut, arg):
    """Start a fresh run of the same watcher (same concurrency group: it waits until this one ends)."""
    r = subprocess.run(["gh", "workflow", "run", "otomasyon.yml", "-f", f"komut={komut}", "-f", f"arg={arg}"],
                       cwd=ROOT, capture_output=True, text=True)
    log(f"{komut} devretti ({arg})" if r.returncode == 0 else f"{komut} devredemedi: {r.stderr[-200:]}")


def _hd_olur(item):
    """1080p goes to Instagram only when this video's test upload passed in 1080p and it never failed since."""
    return bool((item.get("ig_prova") or {}).get("hd")) and not item.get("hd_olmadi")


def on_yukle(item_id):
    """Upload one approved video to Instagram now and keep the container for the publish minute."""
    from publish import instagram
    q = load_json(QUEUE, [])
    item = next(i for i in q if i["id"] == item_id)
    pend = item.get("pending_container")
    if pend and pend.get("at", "") > (now() - dt.timedelta(hours=20)).isoformat():
        code, _ = instagram.status(pend["id"])
        if code in ("FINISHED", "IN_PROGRESS"):
            return code
        if pend.get("hd"):
            item["hd_olmadi"] = True
    if float((item.get("checks") or {}).get("duration") or 0) > IG_MAX_SN or item.get("ig_bol"):
        return "UZUN"   # split into parts at the publish minute (_parcali_yayin)
    m = item.get("music") or {}
    src = local_video(item)
    cid = instagram.start_container(src, item["caption"], audio_id=None if m.get("embedded") else m.get("audio_id"),
                                    thumb_offset=item.get("cover_ms"), hd=_hd_olur(item))
    item["pending_container"] = {"id": cid, "at": now().isoformat(), "hd": instagram.SON_KADEME == "hd"}
    save_json(QUEUE, q)
    log(f"bekçi: {item_id} önceden yüklendi ({cid})")
    return "IN_PROGRESS"


def bekle(arg):
    """Watcher run for one slot, e.g. arg "2026-12-11-1"."""
    date_s, blk = arg.rsplit("-", 1)
    date = dt.date.fromisoformat(date_s)
    at = _slot_dt(date, blk)
    key = f"yayin-{date_s}-{blk}"
    os.environ["HUZUR_BEKCI"] = key
    log(f"bekçi başladı: {date_s} {at:%H:%M}")
    # far away (e.g. tomorrow 16:00 after tonight's 20:00): sleep up to ~5 h, then hand over to a fresh run
    # (GitHub stops a job after 6 h, and its own cron triggers mostly never come; 11 Dec 2026)
    bitis = now() + IS_SURESI
    while at - now() > dt.timedelta(hours=BEKCI_ILERI_SAAT):
        if now() >= bitis:
            r = subprocess.run(["gh", "workflow", "run", "otomasyon.yml", "-f", "komut=bekle", "-f", f"arg={arg}"],
                               cwd=ROOT, capture_output=True, text=True)
            log(f"bekçi devretti: {date_s} {at:%H:%M}" if r.returncode == 0 else f"bekçi devredemedi: {r.stderr[-200:]}")
            return
        time.sleep(600)
    yayinlandi, son_nabiz = False, None
    # the next part's own time (a run taking over at 20:40 must still wait for the 21:00 part, 24 Dec 2026)
    sira = max(at, min((bolum_zamani(i) for i in _bekci_ogeleri(date, blk) if i["state"] == "approved"), default=at))
    while now() < sira + dt.timedelta(minutes=90):
        if (not son_nabiz or now() - son_nabiz > dt.timedelta(minutes=15)
                or now() >= sira - dt.timedelta(minutes=60 if sira == at else 6)):
            _veri("pull")
            _uretim_yaz(key, uretiliyor_at=now().isoformat())   # heartbeat: other runs leave this slot alone
            _veri("push")
            son_nabiz = now()
        items = _bekci_ogeleri(date, blk)
        hazir = [i for i in items if i["state"] == "approved" and not yayin_bekliyor(i)]
        if not items and now() > at:
            break
        bekleyen = [bolum_zamani(i) for i in hazir]
        sira = min(bekleyen, default=sira)
        if now() >= at - dt.timedelta(minutes=BEKCI_ONCE_DK):
            for it in hazir:
                try:
                    on_yukle(it["id"])
                except Exception as e:  # noqa: BLE001  publishing will upload again
                    log(f"bekçi: {it['id']} önceden yüklenemedi: {redact(str(e))[:200]}")
            _veri("push")
        hazir = [i for i in hazir if bolum_zamani(i) <= now()]
        if hazir:
            q = load_json(QUEUE, [])
            for i in q:   # skip Instagram's 30-min retry pause, but keep a hold someone set for later
                if i["id"] in {h["id"] for h in hazir} and i.get("retry_after", "") <= (max(at, bolum_zamani(i)) + dt.timedelta(minutes=35)).isoformat():
                    i.pop("retry_after", None)
            save_json(QUEUE, q)
            publish_slot(blk, date)
            _veri("push")
            if not [i for i in _bekci_ogeleri(date, blk) if i["state"] == "approved"]:
                yayinlandi = True
                break
            sira = min((bolum_zamani(i) for i in _bekci_ogeleri(date, blk) if i["state"] == "approved"), default=sira)
        if now() >= bitis:   # still waiting / retrying when the job is about to be killed
            _uretim_yaz(key, uretiliyor_at=now().isoformat())
            _veri("push")
            _devret("bekle", arg)
            return
        gap = (sira - now()).total_seconds()
        time.sleep(300 if gap > 300 else max(20, gap) if gap > 0 else 180)
    _veri("pull")
    _uretim_yaz(key, uretiliyor_at=None, bitti_at=now().isoformat())
    _veri("push")
    log(f"bekçi bitti: {date_s} {at:%H:%M} ({'yayınlandı' if yayinlandi else 'yayınlanacak onaylı video yoktu ya da olmadı'})")
    bekci_kur()


def zamanli(arg):
    """Publish given videos, in order, at a given minute: arg "ID1,ID2@2026-12-11T21:30" (11 Dec 2026: a series
    that missed its slot goes out after the evening one). Uploads 50 min early like the watcher."""
    ids, _, when = arg.partition("@")
    ids = [x for x in ids.split(",") if x]
    at = dt.datetime.fromisoformat(when).replace(tzinfo=TZI)
    os.environ["HUZUR_BEKCI"] = "zamanli"
    log(f"zamanlı yayın bekliyor: {ids} {at:%d.%m %H:%M}")
    bitis = now() + IS_SURESI
    while at - now() > dt.timedelta(hours=BEKCI_ILERI_SAAT):   # GitHub stops a job after 6 h: hand over
        if now() >= bitis:
            subprocess.run(["gh", "workflow", "run", "otomasyon.yml", "-f", "komut=zamanli", "-f", f"arg={arg}"],
                           cwd=ROOT, capture_output=True, text=True)
            log("zamanlı yayın devretti")
            return
        time.sleep(600)
    while now() < at - dt.timedelta(minutes=BEKCI_ONCE_DK):
        if now() >= bitis:
            _devret("zamanli", arg)
            return
        time.sleep(min(300, max(20, (at - dt.timedelta(minutes=BEKCI_ONCE_DK) - now()).total_seconds())))
    _veri("pull")
    for iid in ids:
        try:
            if next(i for i in load_json(QUEUE, []) if i["id"] == iid)["state"] == "approved":
                on_yukle(iid)
        except Exception as e:  # noqa: BLE001
            log(f"zamanlı: {iid} önceden yüklenemedi: {redact(str(e))[:200]}")
    _veri("push")
    while now() < at:
        if now() >= bitis:
            _devret("zamanli", arg)
            return
        time.sleep(min(60, max(5, (at - now()).total_seconds())))
    son = at + dt.timedelta(minutes=90)
    for iid in ids:
        while now() < son:
            _veri("pull")
            fh = _lock(DATA / ".publish.lock")
            if not fh:
                time.sleep(30)
                continue
            try:
                q = load_json(QUEUE, [])
                it = next(i for i in q if i["id"] == iid)
                if it["state"] != "approved":
                    break
                it.pop("retry_after", None)
                _publish_item(q, it)
            finally:
                fh.close()
            _veri("push")
            if next(i for i in load_json(QUEUE, []) if i["id"] == iid)["state"] != "approved":
                break
            time.sleep(60)
        time.sleep(20)
    log(f"zamanlı yayın bitti: {[(i['id'], i['state']) for i in load_json(QUEUE, []) if i['id'] in ids]}")


def saat_analizi():
    """Weekly: when are OUR followers online (Instagram insight "online_followers", hourly)? Only tells the owner
    when an hour between 12:00 and 22:00 beats the current one by 15 %+; the time itself is fixed by the owner
    (24 Dec 2026: "18.30 kesin")."""
    import requests
    from collections import defaultdict
    from publish import instagram
    tok, me = instagram._env()
    r = requests.get(f"https://graph.facebook.com/{instagram.GV}/{me}/insights",
                     params={"metric": "online_followers", "period": "lifetime", "access_token": tok}, timeout=30).json()
    saat = defaultdict(list)
    for d in r.get("data", []):
        for v in d.get("values", []):
            for h, n in (v.get("value") or {}).items():     # hours are in UTC (Pacific per docs: shift checked below)
                saat[int(h)].append(n)
    if not saat:
        log("saat analizi: Instagram henüz takipçi saat verisi vermiyor; saat aynı kaldı")
        return None
    # Instagram gives hours in the account's reporting time zone (Pacific); convert to Turkey time (+11 h)
    ort = {(h + 11) % 24: sum(v) / len(v) for h, v in saat.items()}
    aday = {h: n for h, n in ort.items() if 12 <= h <= 22}
    if not aday:
        return None
    en = max(aday, key=aday.get)
    simdi = slot_time(ANA_BLOK_SLOT)
    cur = aday.get(int(simdi[:2]), 0)
    yeni = f"{max(12, en - 1):02d}:00"   # post an hour before the peak so the video is fresh when they arrive
    if yeni != simdi and aday[en] > cur * 1.15:
        notify(f"🕖 Takipçilerin en çok {en:02d}:00'te çevrimiçi. Yayın saati {simdi} olarak kaldı; "
               f"istersen {yeni} yapabilirim.")
        log(f"saat analizi: öneri {simdi} -> {yeni} (saat değişmedi)")
        return yeni
    log(f"saat analizi: en yoğun {en:02d}:00, saat {simdi} kaldı")
    return None


def bekci_kur():
    """Start the watcher for the nearest coming slot (up to BEKCI_ZINCIR_SAAT ahead), once (cloud only)."""
    if not CLOUD:
        return
    t = now()
    for d in (t.date(), t.date() + dt.timedelta(days=1)):
        for blk in SLOTS:
            at = _slot_dt(d, blk)
            if not (t < at <= t + dt.timedelta(hours=BEKCI_ZINCIR_SAAT)):
                continue
            from config import AKTIF_BLOKLAR
            if blk not in AKTIF_BLOKLAR and not _bekci_ogeleri(d, blk):
                continue   # an old block with nothing in it
            k = f"bekci-{d.isoformat()}-{blk}"
            st = load_json(STATE, {})
            if st.get(k):
                return   # nearest slot already has its watcher; it starts the next one when it is done
            st[k] = t.isoformat()
            save_json(STATE, st)
            _veri("push")
            r = subprocess.run(["gh", "workflow", "run", "otomasyon.yml", "-f", "komut=bekle",
                                "-f", f"arg={d.isoformat()}-{blk}"], cwd=ROOT, capture_output=True, text=True)
            log(f"bekçi kuruldu: {d} {at:%H:%M}" if r.returncode == 0 else f"bekçi kurulamadı: {r.stderr[-200:]}")
            return   # one watcher at a time: the nearest slot

def yayin_bekliyor(i):
    """A series the owner wants to confirm in chat before it goes out (state "yayin_sor": [series_id]),
    unless this video was cleared ("yayin_izin": [id]). 8 Dec 2026: the remade Yavuz series."""
    st = load_json(STATE, {})
    return i.get("series_id") in st.get("yayin_sor", []) and i["id"] not in st.get("yayin_izin", [])


def _publish_slot(slot: str, date: dt.date | None = None):
    from publish import instagram
    date = date or now().date()
    q = load_json(QUEUE, [])
    key = lambda i: (i["date"], slot_time(i["slot"]), i["slot"])  # noqa: E731
    here = (date.isoformat(), slot_time(slot))
    due = sorted((i for i in q if not i.get("test") and i["state"] == "approved" and not yayin_bekliyor(i)
                  and key(i)[:2] <= here and (bolum_zamani(i) <= now() or i["date"] < ARALIKLI_BASLANGIC)
                  and i.get("retry_after", "") <= now().isoformat()), key=key)
    own = next((i for i in q if i["date"] == date.isoformat() and block(i["slot"]) == block(slot)
                and not i.get("test") and i["state"] in ("sent", "produced")), None)
    if own and own["state"] in ("sent", "produced"):
        notify(f"⏳ <b>{own['title']}</b> henüz onaylanmadı, yayınlanmadı. "
               "Onaylarsan bir sonraki yayın saatinde gider.")
    if not due:
        log(f"publish slot{slot}: nothing approved")
        return
    for item in due:  # oldest first; a series goes out as one block at its last part's slot
        group = series_group(q, item)
        if len(group) == 1:
            _publish_item(q, item)
            return
        last = max(key(i)[:2] for i in group)
        if here < last:
            continue  # wait for the series' last slot
        if not all(i["state"] == "approved" for i in group):
            missing = [i["title"] for i in group if i["state"] != "approved"]
            st = load_json(STATE, {})
            if st.get(f"seri-bekliyor-{item['series_id']}") != now().date().isoformat():
                st[f"seri-bekliyor-{item['series_id']}"] = now().date().isoformat()
                save_json(STATE, st)
                notify("⏳ Seri aynı akşam yayınlanacak, şu bölümlerin onayı bekleniyor: " + ", ".join(missing))
            continue
        publish_series(group)
        return
    log(f"publish slot{slot}: series waiting for their last slot / approvals")


def series_group(q, item):
    """All parts of item's series that are in the queue (published ones excluded)."""
    if int(item.get("parts") or (item.get("plan") or {}).get("parts", 1)) <= 1:
        return [item]
    g = [i for i in q if i.get("series_id") == item.get("series_id") and not i.get("test")
         and i["state"] not in ("rejected", "published", "obsolete_old_style")]
    return sorted(g, key=lambda i: int(i.get("part", 0)))


def publish_series(group):
    """Part 1 first, then 2, 3 … (owner's choice: the story is posted in reading order)."""
    for it in sorted(group, key=lambda i: int(i.get("part", 0))):
        if it["date"] >= ARALIKLI_BASLANGIC and bolum_zamani(it) > now():
            log(f"seri: {it['id']} kendi saatini bekliyor ({bolum_zamani(it):%H:%M})")
            return
        q = load_json(QUEUE, [])
        cur = next(i for i in q if i["id"] == it["id"])
        cur.pop("retry_after", None)
        _publish_item(q, cur)
        if cur.get("state") != "published":
            log(f"series stopped at {cur['id']} (not published)")
            return
        time.sleep(20)


def publish_item(item_id):
    """Publish one specific approved video now (owner's request), with the same safety as a slot."""
    fh = _lock(DATA / ".publish.lock")
    if not fh:
        log("publish already running")
        return
    try:
        q = load_json(QUEUE, [])
        item = next(i for i in q if i["id"] == item_id)
        if item["state"] != "approved":
            raise RuntimeError(f"{item_id} onaylı değil ({item['state']})")
        item.pop("retry_after", None)
        _publish_item(q, item)
    finally:
        fh.close()


def _publish_item(q, item):
    from publish import instagram
    try:
        pend = item.get("pending_container")  # uploaded earlier, Instagram may still be processing it
        if pend and pend.get("at", "") < (now() - dt.timedelta(hours=23)).isoformat():
            pend = None  # containers expire after 24 h
        if pend:
            code, _ = instagram.status(pend["id"])
            stuck = code == "IN_PROGRESS" and pend.get("at", "") < (now() - dt.timedelta(hours=3)).isoformat()
            if code in ("ERROR", "EXPIRED") or stuck:
                log(f"container {pend['id']} {'stuck 3h+' if stuck else code}; uploading again")
                if pend.get("hd"):
                    item["hd_olmadi"] = True   # next try: the usual 720p copy
                pend = None
        if not pend:
            m = item.get("music") or {}
            src = local_video(item)
            want = float((item.get("checks") or {}).get("duration") or 0)
            from media import mix as _mix
            if want and abs(_mix.duration(src) - want) > 2:  # never post a cut-off video
                raise RuntimeError(f"video eksik görünüyor: {_mix.duration(src):.1f}/{want:.1f} sn")
            if _mix.duration(src) > IG_MAX_SN or item.get("ig_bol") or item.get("ig_parcalar"):
                res = _parcali_yayin(q, item, src)
                item["publish_tries"] = 0
                return _yayinlandi(q, item, res)
            try:
                cid = instagram.start_container(src, item["caption"],
                                                audio_id=None if m.get("embedded") else m.get("audio_id"),
                                                thumb_offset=item.get("cover_ms"), hd=_hd_olur(item))
            except Exception as e:  # noqa: BLE001
                if _mix.duration(src) <= IG_BOL_SN:
                    raise
                log(f"publish: {item['id']} tek parça yüklenemedi ({redact(str(e))[:120]}); ikiye bölünüyor")
                res = _parcali_yayin(q, item, src)
                item["publish_tries"] = 0
                return _yayinlandi(q, item, res)
            pend = item["pending_container"] = {"id": cid, "at": now().isoformat(), "hd": instagram.SON_KADEME == "hd"}
            save_json(QUEUE, q)
            code = None
            for _ in range(10):  # usually ready in under a minute
                time.sleep(30)
                code, _ = instagram.status(cid)
                if code != "IN_PROGRESS":
                    break
        if code == "IN_PROGRESS":  # Instagram is slow today: check again in 10 min, never upload twice
            item["retry_after"] = (now() + dt.timedelta(minutes=10)).isoformat()
            if not item.get("slow_notified"):
                item["slow_notified"] = True
                notify(f"⏳ {item['title']}: Instagram videoyu yavaş işliyor. Hazır olunca kendiliğinden yayınlanacak.")
            save_json(QUEUE, q)
            log(f"publish: container {pend['id']} still processing, will check again")
            return
        if code != "FINISHED":
            if pend.get("hd"):
                item["hd_olmadi"] = True
            item.pop("pending_container", None)
            raise RuntimeError(f"container {code}")
        res = instagram.publish(pend["id"])
    except Exception as e:
        tries = item.get("publish_tries", 0) + 1
        item["publish_tries"] = tries
        if tries < 8:  # Meta side hiccups: stay approved, retry in 30 min (tick), tell the user once
            # a half-published split (part 1 out) must not leave part 2 waiting long
            item["retry_after"] = (now() + dt.timedelta(minutes=5 if item.get("ig_parcalar") else 30)).isoformat()
            if tries == 1:
                notify(f"⚠️ Instagram yüklemeyi şimdilik kabul etmedi ({item['title']}). "
                       "30 dakikada bir tekrar deneyeceğim.")
        else:
            item["state"] = "failed"
            notify(f"🚨 Yayın 8 denemede de olmadı ({item['title']}): {redact(str(e))[:300]}")
        save_json(QUEUE, q)
        log(f"publish failed (try {tries}): {e}")
        return
    _yayinlandi(q, item, res)


def _yayinlandi(q, item, res):
    if item.get("video_asset") and not youtube_hazir():  # with YouTube on, the copy is kept for the upload
        asset_del(item["video_asset"])
    item.update(state="published", media_id=res["media_id"], permalink=res["permalink"],
                published_at=now().isoformat())
    save_json(QUEUE, q)
    record_history(item)
    linkler = "\n".join(p["permalink"] for p in item.get("ig_parcalar") or []) or res["permalink"]
    notify(f"✅ Yayında: <b>{item['title']}</b>\n{linkler}")
    log(f"published {item['id']} -> {res['permalink']}")


# 17 Dec 2026: Meta's API drops every Reel longer than ~105 s (rupload, lighter copies and link fetch all
# failed for the 125 s Hz. Ömer video; 60-105 s pass). A longer video goes out as "1/2" and "2/2", cut at the
# sentence end nearest the middle; part 2 gets its own cover. YouTube/Facebook still get the whole video.
IG_MAX_SN = 110       # longer: split at once; 95-110 s: split only if the normal upload fails
IG_BOL_SN = 95


def _kesim_noktasi(item, sure):
    """Cut where a SCENE ends on a full sentence, nearest the middle (18 Dec 2026, owner: parts felt half-told)."""
    run = RUNS / item["date"] / f"slot{item['slot']}"
    w = (load_json(run / "voice.json", {}) or {}).get("words") or []
    sahne = [len(re.sub(r"\[[^\]]*\]", " ", sc.get("narration", "")).split())
             for sc in (load_json(run / "script.json", {}) or {}).get("scenes") or []]
    cumle = {i: (a["e"] + b["s"]) / 2 for i, (a, b) in enumerate(zip(w, w[1:]))
             if a["w"].rstrip()[-1:] in '.!?"”…' and 25 < a["e"] < sure - 25}
    if not cumle:
        return sure / 2
    sonlar, toplam = [], 0
    for n in sahne[:-1]:
        toplam += n
        i = round(toplam * len(w) / sum(sahne)) - 1   # last spoken word of this scene
        yakin = min(cumle, key=lambda j: abs(j - i))
        if abs(yakin - i) <= 3:
            sonlar.append(cumle[yakin])
    orta = [t for t in sonlar if 0.38 * sure <= t <= 0.62 * sure]
    return min(orta or cumle.values(), key=lambda t: abs(t - sure / 2))


def _parcalar(item, src):
    """Make the two part files (once) and their captions: [(path, caption, thumb_offset), …]."""
    import subprocess
    from media import cover, mix as _mix
    sure = _mix.duration(src)
    kes = item.get("ig_kesim") or round(_kesim_noktasi(item, sure), 2)
    item["ig_kesim"] = kes
    klasor = Path(src).parent / "bol"
    klasor.mkdir(exist_ok=True)
    baslik = re.sub(r"\s*\d+/\d+\s*$", "", item["title"]).strip()
    ust, alt = (item["caption"].split("\n\n", 1) + [""])[:2]
    out = []
    for no in (1, 2):
        f = klasor / f"{item['id']}_p{no}.mp4"
        if not f.exists() or f.stat().st_size < 100_000:
            zaman = ["-t", f"{kes}"] if no == 1 else ["-ss", f"{kes}"]
            ses = "afade=t=out:st=%.2f:d=0.6" % (kes - 0.6) if no == 1 else "afade=t=in:st=0:d=0.3"
            gorsel = ["-i", str(src)]
            if no == 1:   # last 2.5 s say there is a part 2, so the ending does not read as cut off
                kart = cover.devam_karti(klasor / "devam.png")
                gorsel = ["-i", str(src), "-i", str(kart), "-filter_complex",
                          f"[0:v][1:v]overlay=0:0:enable='gte(t,{max(kes - 2.5, 0):.2f})'[v]",
                          "-map", "[v]", "-map", "0:a"]
            subprocess.run(["ffmpeg", "-y", "-v", "error", *(zaman if no == 2 else []), *gorsel,
                            *(zaman if no == 1 else []), "-af", ses, "-c:v", "libx264", "-crf", "20", "-preset",
                            "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
                            str(f)], check=True)
            if no == 2:
                cover.stamp(f, cover.make_for(f, baslik, 2, 2))
        metin = (ust if no == 1 else f"{baslik} — 2. bölüm") + "\n\n" + alt
        metin = re.sub(r"Tek bölüm: *", f"{no}. bölüm / 2: ", metin)
        if no == 1:
            metin = metin.replace(f"1. bölüm / 2: {baslik}", f"1. bölüm / 2: {baslik} — devamı profilde")
        out.append((f, metin, item.get("cover_ms") if no == 1 else cover.COVER_MS))
    return out


def _parcali_yayin(q, item, src):
    """Publish a too-long video as two Reels; parts already out are never posted again."""
    from publish import instagram
    item.setdefault("ig_parcalar", [])
    parcalar = _parcalar(item, src)
    save_json(QUEUE, q)
    for no, (f, metin, kapak) in enumerate(parcalar, 1):
        if len(item["ig_parcalar"]) >= no:
            continue
        cid = instagram.start_container(f, metin, thumb_offset=kapak)
        code = None
        for _ in range(20):
            time.sleep(30)
            code, _ = instagram.status(cid)
            if code != "IN_PROGRESS":
                break
        if code != "FINISHED":
            raise RuntimeError(f"bölüm {no}: container {code}")
        item["ig_parcalar"].append(instagram.publish(cid))
        save_json(QUEUE, q)
        log(f"published {item['id']} part {no}/2 -> {item['ig_parcalar'][-1]['permalink']}")
        if no == 1:
            time.sleep(20)
    return item["ig_parcalar"][0]


def hd_dene(item_id):
    """One-off check from the cloud (27 Dec 2026): does Instagram take a 1080p file of a real length from here?
    The stored copy is enlarged just for the test; the container is never published."""
    from publish import instagram
    item_id, _, mb = item_id.partition(":")   # "2026-12-28-1:12" = as a 12 MB file
    instagram.IG_HD_MB = float(mb or instagram.IG_HD_MB)
    item = next(i for i in load_json(QUEUE, []) if i["id"] == item_id)
    src = Path(local_video(item))
    buyuk = src.with_name("hd_dene_ig0.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", "scale=1080:1920",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-b:v", "1900k", "-maxrate", "2100k",
                    "-bufsize", "4200k", "-c:a", "copy", str(buyuk)], check=True)
    t0 = time.time()
    cid = instagram.start_container(buyuk, "prova (yayınlanmayacak)", hd=True)
    kademe, code = instagram.SON_KADEME, None
    for _ in range(16):
        code, _ = instagram.status(cid)
        if code != "IN_PROGRESS":
            break
        time.sleep(15)
    log(f"hd deneme: sınır {instagram.IG_HD_MB} MB, giden kopya {kademe}, sonuç {code}, {time.time() - t0:.0f} sn")
    buyuk.unlink(missing_ok=True)


def ig_prova():
    """17 Dec 2026 (owner: "bir daha böyle hata çıkmasın"): every video of the next 3 days is test-uploaded to
    Instagram once, days before its slot (a container is made, never published; it expires by itself).
    Rejected and long → it is marked to go out in two parts, and the parts are test-uploaded too.
    Rejected and short → Telegram warning while there is still time."""
    from media import mix as _mix
    from publish import instagram
    q = load_json(QUEUE, [])
    t = now()
    sinir = (t.date() + dt.timedelta(days=3)).isoformat()
    for item in q:
        if item.get("test") or item["state"] not in ("approved", "sent") or not (t.date().isoformat() <= item["date"] <= sinir):
            continue
        pr = item.get("ig_prova") or {}
        if pr.get("sonuc") == "ok" or (pr.get("at", "") > (t - dt.timedelta(hours=6)).isoformat()):
            continue
        try:
            src = local_video(item)
        except Exception as e:  # noqa: BLE001  not produced yet
            log(f"ig prova: {item['id']} video yok ({e})")
            continue
        sure = _mix.duration(src)
        pr = {"at": t.isoformat(), "sure": round(sure, 1)}
        try:
            if sure > IG_MAX_SN or item.get("ig_bol"):
                raise RuntimeError("uzun")
            cid = instagram.start_container(src, "prova (yayınlanmayacak)", hd=instagram.IG_HD)
            if instagram.SON_KADEME == "hd":   # 1080p arrived: is it also processed to the end?
                for _ in range(12):
                    time.sleep(15)
                    code, _ = instagram.status(cid)
                    if code != "IN_PROGRESS":
                        break
                pr["hd"] = code == "FINISHED"
                log(f"ig prova: {item['id']} 1080p {code}")
            pr["sonuc"] = "ok"
            log(f"ig prova: {item['id']} ({sure:.0f} sn) Instagram kabul etti")
        except Exception as e:  # noqa: BLE001
            if sure > IG_BOL_SN:
                try:
                    for f, _, _ in _parcalar(item, src):
                        instagram.start_container(f, "prova (yayınlanmayacak)")
                    item["ig_bol"] = True
                    pr["sonuc"] = "ok"
                    log(f"ig prova: {item['id']} ({sure:.0f} sn) tek parça olmuyor; iki bölüm kabul edildi")
                except Exception as e2:  # noqa: BLE001
                    pr["sonuc"] = "hata"
                    pr["hata"] = redact(str(e2))[:200]
            else:
                pr["sonuc"] = "hata"
                pr["hata"] = redact(str(e))[:200]
            if pr["sonuc"] == "hata" and not (item.get("ig_prova") or {}).get("uyarildi"):
                pr["uyarildi"] = True
                notify(f"⚠️ Instagram <b>{item['title']}</b> ({item['date']}) videosunu deneme yüklemesinde kabul "
                       f"etmedi. 6 saatte bir yeniden deniyorum. Hata: {pr['hata'][:150]}")
        item["ig_prova"] = pr
        save_json(QUEUE, q)



# ------------------------------------------------------------------ YouTube Shorts
YOUTUBE = DATA / "youtube.json"
YT_BASLANGIC = "2026-12-09T21:00"   # API audit approved 9 Dec 2026; only videos posted from then on go to YouTube
YT_MAX_DENEME = 5


def youtube_hazir():
    from publish import youtube
    return bool(os.environ.get("YOUTUBE_REFRESH_TOKEN")) or (youtube.CONF / "youtube_token.json").exists()


def _yt_kayit(item_id, **kw):
    y = load_json(YOUTUBE, {})
    r = y.setdefault(item_id, {})
    r.update(kw, guncel=now().isoformat())
    save_json(YOUTUBE, y)
    return r


YT_GUNLUK_SERI = 1   # owner, 15 Dec 2026: "her gün 1 tane seri" (was: every new post at once + 2 old series a day)
YT_ONCE = ("sahabe", "kandil", "alim")
YT_SAAT = 18         # a day's series goes up from this hour on (Shorts evening audience)


def _yt_baslik(item):
    return f"{item['title'].removesuffix(' 1/1')} #Shorts"


def _yt_norm(t):
    return " ".join(t.lower().replace("#shorts", "").split())


def _yt_anahtar(item):
    """One record per Instagram post (its media id). Queue ids change when the plan is reshuffled ("b"
    suffixes, 11 Dec 2026) and that uploaded the same video twice; a media id never changes."""
    return f"m:{item['media_id']}"


def _yt_seri(item):
    return (item.get("plan") or {}).get("series_id") or item.get("series_id") or item["title"].rsplit(" ", 1)[0]


def _yt_sira(kanal):
    """Series to put on YouTube, oldest Instagram series first, part 1 first. Something already on the channel
    with the same title counts as done (15 Dec 2026: two videos had gone up twice). Returns the parts still
    missing, grouped per series."""
    y = load_json(YOUTUBE, {})
    pub = [i for i in load_json(QUEUE, []) if i.get("state") == "published" and not i.get("test") and i.get("media_id")]
    seriler = {}
    for i in pub:
        seriler.setdefault(_yt_seri(i), []).append(i)
    sira = []
    # 27 Dec 2026 (owner approved the growth plan): all 10 Shorts above 1,000 views were companions, scholars or
    # holy nights, no battle passed 576; those series go up first, then the rest, each group oldest first
    def once(g):
        return ((g[0].get("plan") or {}).get("category") not in YT_ONCE, min(i.get("published_at", "") for i in g))
    for g in sorted(seriler.values(), key=once):
        g = sorted(g, key=lambda i: int(i.get("part") or 1))
        kalan = [i for i in g if not y.get(_yt_anahtar(i), {}).get("video_id") and _yt_norm(_yt_baslik(i)) not in kanal]
        if kalan:
            sira.append(kalan)
    return sira


def _yt_video(item):
    """The file for YouTube: the stored copy if it is still there, else the post itself from Instagram (exactly
    the video that aired). Returns (path, temporary)."""
    if item.get("video_asset"):
        try:
            return local_video(item), False
        except Exception as e:  # noqa: BLE001  the copy is usually deleted after Instagram; fall back
            log(f"youtube: kayıtlı kopya yok ({item['id']}), Instagram'dan alınıyor: {e}")
    from publish import instagram
    out = RUNS / item["date"] / f"slot{item['slot']}" / f"{item['id']}__instagram.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    instagram.download(item["media_id"], out)
    return str(out), True


YT_MUZIK = DATA / "music" / "youtube.json"   # royalty-free tracks for YouTube only (15 Dec 2026, owner)


def yt_muzik_sec(item):
    """A royalty-free track for the YouTube copy: same mood as the episode; one track per series (all its
    parts sound alike); spread over the series so the channel does not hear the same tune every day."""
    lib = [m for m in load_json(YT_MUZIK, []) if m.get("approved")]
    if not lib:
        return None
    seri = _yt_seri(item)
    once = [r.get("muzik") for r in load_json(YOUTUBE, {}).values() if r.get("seri") == seri and r.get("muzik")]
    for m in lib:   # the series already has a track on YouTube: every part keeps it
        if once and m["audio_id"] == once[0]:
            return dict(m, start=float(m.get("start", 0)))
    mood = (item.get("script_meta") or {}).get("mood") or (item.get("plan") or {}).get("mood") or "huzun"
    yakin = {"huzun": ("huzun", "huzur"), "huzur": ("huzur", "huzun"), "destan": ("destan", "gerilim"),
             "gerilim": ("gerilim", "destan")}.get(mood, (mood,))
    pool = [m for m in lib if m.get("mood") == mood] or [m for m in lib if m.get("mood") in yakin] or lib
    import zlib
    m = dict(pool[zlib.crc32(_yt_seri(item).encode()) % len(pool)])
    m["start"] = float(m.get("start", 0))
    return m


def _sus_tasi(item, m):
    """The silences timed to the narration (music "sus") belong to the video: the royalty-free copy keeps them."""
    sus = (item.get("music") or {}).get("sus")
    return dict(m, sus=sus) if sus else m


def yt_surumu(item):
    """The video for YouTube with the Instagram music swapped for a royalty-free track (Instagram's catalogue
    music is not licensed on YouTube; Content ID would take the revenue). Narration-only copy + new bed + the
    same sound effects. Returns (path, track) or (None, None) when it cannot be made safely."""
    from media import mix
    m = yt_muzik_sec(item)
    if not m:
        return None, None
    # the narration-only copy by this exact id, in its own file: run folders are shared by reshuffled ids
    # ("2026-12-07-2" and "2026-12-07-2b"), so a file found lying in the folder may belong to another video
    run = RUNS / item["date"] / f"slot{item['slot']}"
    run.mkdir(parents=True, exist_ok=True)
    ses = run / f"{item['id']}__ses.mp4"
    try:
        for deneme in range(3):   # downloads drop now and then (15 Dec 2026)
            if ses.exists():
                break
            try:
                _gh("download", ASSET_TAG, "-p", f"{item['id']}_voice.mp4", "-D", str(run), "--clobber")
                (run / f"{item['id']}_voice.mp4").rename(ses)
            except Exception:  # noqa: BLE001
                if deneme == 2:
                    raise
                time.sleep(20)
    except Exception as e:  # noqa: BLE001
        log(f"youtube: anlatım kopyası yok ({item['id']}): {e}")
        return None, None
    ig = (item.get("checks") or {}).get("duration")
    if ig and abs(mix.duration(ses) - float(ig)) > 1.5:   # a neighbour's file (ids were reshuffled once): never
        log(f"youtube: anlatım kopyası bu videoya ait değil ({item['id']}: {mix.duration(ses):.1f} sn ≠ {ig} sn)")
        return None, None
    out = run / f"{item['id']}__youtube.mp4"
    try:
        mix.mix(ses, _sus_tasi(item, m), out, sfx=item.get("sfx"))
    finally:
        ses.unlink(missing_ok=True)
    return out, m


RAPOR = DATA / "aylik_rapor.json"   # owner, 15 Dec 2026: "1 ayın sonunda ne olduğunu Telegram'dan paylaş"
RAPOR_TARIHI = "2027-01-15T20:30"


def _kanal_ozeti():
    from publish import instagram, youtube
    o = {"at": now().isoformat()}
    try:
        tok, ig = instagram._env()
        import requests
        j = requests.get(f"https://graph.facebook.com/{instagram.GV}/{ig}", timeout=30, params={
            "fields": "followers_count,media_count", "access_token": tok}).json()
        o["ig_takipci"], o["ig_video"] = j.get("followers_count"), j.get("media_count")
    except Exception as e:  # noqa: BLE001
        o["ig_hata"] = str(e)[:120]
    try:
        import requests
        h = {"Authorization": f"Bearer {youtube.access_token()}"}
        st = requests.get(f"{youtube.API}/channels", params={"part": "statistics", "mine": "true"}, headers=h,
                          timeout=30).json()["items"][0]["statistics"]
        o["yt_abone"], o["yt_izlenme"], o["yt_video"] = int(st["subscriberCount"]), int(st["viewCount"]), int(st["videoCount"])
    except Exception as e:  # noqa: BLE001
        o["yt_hata"] = str(e)[:120]
    return o


def aylik_rapor():
    """Snapshot on the first run, the report on RAPOR_TARIHI (once): followers, views, best videos, YouTube,
    Facebook, comments, problems. Sent to Telegram."""
    r = load_json(RAPOR, {})
    if not r.get("baslangic"):
        r["baslangic"] = _kanal_ozeti()
        save_json(RAPOR, r)
        return
    if r.get("gonderildi") or now().isoformat() < RAPOR_TARIHI:
        return
    b, s = r["baslangic"], _kanal_ozeti()
    bas = b["at"][:10]
    q = [i for i in load_json(QUEUE, []) if i.get("state") == "published" and i.get("published_at", "")[:10] >= bas]
    vids = load_json(DATA / "insights.json", {}).get("videos", {})
    ist = []
    for i in q:
        v = vids.get(i.get("media_id"), {})
        m = v.get("72") or v.get("24") or {}
        ist.append((m.get("views") or 0, (m.get("ig_reels_avg_watch_time") or 0) / 1000, i["title"]))
    ist.sort(reverse=True)
    top = "\n".join(f"  • {t} — {v:,} izlenme, {w:.0f} sn".replace(",", ".") for v, w, t in ist[:5])
    ort = sum(v for v, _, _ in ist) / len(ist) if ist else 0
    yt = load_json(YOUTUBE, {})
    yt_n = sum(1 for x in yt.values() if (x.get("yuklendi_at") or "")[:10] >= bas)
    fb_n = sum(1 for x in load_json(FACEBOOK, {}).values() if x.get("video_id"))
    yr_n = sum(1 for x in load_json(YORUMLAR, {}).values() if x.get("cevap") and x.get("at", "")[:10] >= bas)
    fark = lambda a, k: (s.get(k) or 0) - (b.get(k) or 0)  # noqa: E731
    metin = (f"📊 <b>1 aylık rapor</b> ({bas} → {now().date().isoformat()})\n\n"
             f"<b>Instagram</b>: {s.get('ig_takipci')} takipçi ({fark(0, 'ig_takipci'):+d}), {len(q)} video yayınlandı, "
             f"video başı ortalama {ort:,.0f} izlenme\n{top}\n\n".replace(",", ".")
             + f"<b>YouTube</b>: {s.get('yt_abone')} abone ({fark(0, 'yt_abone'):+d}), toplam {s.get('yt_izlenme'):,} izlenme "
               f"({fark(0, 'yt_izlenme'):+,}), bu ay {yt_n} Short yüklendi (telifsiz müzikli)\n".replace(",", ".")
             + f"<b>Facebook</b>: {fb_n} Reels\n<b>Yorum cevabı</b>: {yr_n}\n\n"
               f"Para kazanma şartı (YouTube): 1.000 abone + 90 günde 10 milyon Shorts izlenmesi.")
    notify(metin)
    r.update(bitis=s, gonderildi=now().isoformat())
    save_json(RAPOR, r)


def youtube_sync():
    """One series a day goes to the YouTube channel as public Shorts (owner, 15 Dec 2026), oldest missing series
    first, all its parts in order. The channel's own upload list is checked before every upload, so a video
    whose title is already there is never uploaded again."""
    if not youtube_hazir() or now().hour < YT_SAAT:
        return
    from publish import youtube
    _veri("pull")
    y = load_json(YOUTUBE, {})
    bugun = now().date().isoformat()
    bugun_seriler = {r.get("seri") for r in y.values() if (r.get("yuklendi_at") or "").startswith(bugun) and r.get("seri")}
    kanal = {_yt_norm(v["title"]): v["id"] for v in youtube.uploads()}
    for kalan in _yt_sira(kanal):
        seri = _yt_seri(kalan[0])
        if seri not in bugun_seriler and len(bugun_seriler) >= YT_GUNLUK_SERI:
            return
        for item in kalan:
            key = _yt_anahtar(item)
            r = load_json(YOUTUBE, {}).get(key, {})
            at = r.get("yukleniyor_at")
            if (r.get("deneme", 0) >= YT_MAX_DENEME or r.get("sonraki", "") > now().isoformat()
                    or (at and now() - dt.datetime.fromisoformat(at) < dt.timedelta(hours=2))):
                return   # keep series order: a part that is waiting holds back the next ones
            # last look at the channel right before the upload (another run may have just put it up)
            kanal = {_yt_norm(v["title"]): v["id"] for v in youtube.uploads()}
            if _yt_norm(_yt_baslik(item)) in kanal:
                _yt_kayit(key, video_id=kanal[_yt_norm(_yt_baslik(item))], seri=seri, kuyruk_id=item["id"], hata=None)
                _veri("push")
                continue
            _yt_kayit(key, deneme=r.get("deneme", 0) + 1, yukleniyor_at=now().isoformat(), seri=seri, kuyruk_id=item["id"])
            _veri("push")
            gecici, src, muzik = False, None, None
            try:
                src, muzik = yt_surumu(item)
                gecici = bool(src)
                if not src:
                    if load_json(YT_MUZIK, []):   # a YouTube copy with Instagram's music would only earn for others
                        raise RuntimeError("telifsiz müzikli YouTube sürümü yapılamadı")
                    src, gecici = _yt_video(item)
                desc = item.get("caption", "").replace("profilde", "kanalda")
                if muzik:
                    sanatci = f" – {muzik['sanatci']}" if muzik.get("sanatci") not in (None, "", "Pixabay") else ""
                    desc += f"\n\nMüzik: {muzik.get('baslik')}{sanatci} (Pixabay)"
                vid = youtube.upload(src, _yt_baslik(item), desc, privacy="public",
                                     tags=["İslam tarihi", "tarih", "Osmanlı", "Türk tarihi", "Asırların Sesi"])
            except Exception as e:  # noqa: BLE001
                r = _yt_kayit(key, yukleniyor_at=None, hata=redact(str(e))[:300],
                              sonraki=(now() + dt.timedelta(minutes=30)).isoformat())
                _veri("push")
                log(f"youtube upload failed {item['id']} (try {r.get('deneme')}): {e}")
                if r.get("deneme", 0) >= YT_MAX_DENEME:
                    notify(f"🚨 YouTube'a {YT_MAX_DENEME} denemede yüklenemedi ({item['title']}): {redact(str(e))[:250]}")
                return
            finally:
                if gecici and src:
                    Path(src).unlink(missing_ok=True)
            _yt_kayit(key, video_id=vid, url=f"https://youtube.com/shorts/{vid}", yukleniyor_at=None, hata=None,
                      yuklendi_at=now().isoformat(), muzik=(muzik or {}).get("audio_id"))
            _veri("push")
            if item.get("video_asset") and not gecici:
                asset_del(item["video_asset"])
            log(f"youtube {item['id']} -> https://youtube.com/shorts/{vid}")
            notify(f"▶️ YouTube'da: <b>{item['title']}</b>\nhttps://youtube.com/shorts/{vid}")
        bugun_seriler.add(seri)


# ------------------------------------------------------------------ Instagram story (10 Dec 2026, owner)
HIKAYE = DATA / "hikaye.json"
HIKAYE_BASLANGIC = "2026-12-10T14:30"   # videos posted from then on also go to the story


def hikaye_kes(item, out):
    """A <= 59 s story copy (the API's limit is 60 s): cut at the last sentence end, 'TAMAMI PROFİLDE' at the end."""
    import numpy as np
    from PIL import Image
    from media import render
    src = Path(local_video(item))
    run = RUNS / item["date"] / f"slot{item['slot']}"
    words = load_json(run / "voice.json", {}).get("words", [])
    off = load_json(run / "storyboard.json", {}).get("offset", 0.4)
    from media.mix import duration
    total = duration(src)
    if total <= 59.0:
        cut = total
    else:
        ends = [w["e"] + off for w in words if w["w"].rstrip('"\'”’»').endswith((".", "?", "!", "…"))
                and w["e"] + off <= 58.3]
        if not ends:
            return None
        cut = min(59.0, ends[-1] + 0.35)
    png = run / "profilde.png"
    Image.fromarray(np.clip(render.headline_img("TAMAMI", "PROFİLDE", render.GOLD), 0, 255).astype("uint8"),
                    "RGBA").save(png)
    w = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width",
                            "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout.strip() or 1080)
    sc = f"scale={w}:-1," if w != 1080 else ""
    fc = (f"[1:v]{sc}format=rgba[p];[0:v][p]overlay=0:H*0.375:enable='gte(t,{max(0, cut - 4.4):.2f})',"
          f"fade=t=out:st={cut - 0.6:.2f}:d=0.6[v]")
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src), "-i", str(png), "-t", f"{cut:.2f}",
                    "-filter_complex", fc, "-map", "[v]", "-map", "0:a", "-af", f"afade=t=out:st={cut - 1.0:.2f}:d=1.0",
                    "-c:v", "libx264", "-crf", "21", "-preset", "fast", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", str(out)], check=True)
    return out


def hikaye_sync(limit=2):
    """Each new series (its part 1) and each single video also goes to the Instagram story, once."""
    from publish import instagram
    q = load_json(QUEUE, [])
    todo = sorted((i for i in q if i.get("state") == "published" and not i.get("test")
                   and i.get("published_at", "") >= HIKAYE_BASLANGIC and int(i.get("part") or 1) == 1
                   and not load_json(HIKAYE, {}).get(i["id"], {}).get("media_id")),
                  key=lambda i: i.get("published_at", ""))
    if not todo:
        return
    _veri("pull")
    for item in todo[:limit]:
        r = load_json(HIKAYE, {}).get(item["id"], {})
        at = r.get("yukleniyor_at")
        if r.get("media_id") or r.get("deneme", 0) >= 3 or (at and now() - dt.datetime.fromisoformat(at) < dt.timedelta(hours=1)):
            continue
        y = load_json(HIKAYE, {})
        y[item["id"]] = dict(r, deneme=r.get("deneme", 0) + 1, yukleniyor_at=now().isoformat(), guncel=now().isoformat())
        save_json(HIKAYE, y)
        _veri("push")
        try:
            out = hikaye_kes(item, RUNS / item["date"] / f"slot{item['slot']}" / f"{item['id']}_hikaye.mp4")
            if not out:
                raise RuntimeError("cümle sonu bulunamadı")
            cid = instagram.start_story(out)
            code = "IN_PROGRESS"
            for _ in range(20):
                time.sleep(15)
                code, _ = instagram.status(cid)
                if code != "IN_PROGRESS":
                    break
            if code != "FINISHED":
                raise RuntimeError(f"story container {code}")
            res = instagram.publish(cid)
        except Exception as e:  # noqa: BLE001
            y = load_json(HIKAYE, {})
            y[item["id"]] = dict(y.get(item["id"], {}), yukleniyor_at=None, hata=redact(str(e))[:200], guncel=now().isoformat())
            save_json(HIKAYE, y)
            _veri("push")
            log(f"hikaye olmadı {item['id']}: {e}")
            continue
        y = load_json(HIKAYE, {})
        y[item["id"]] = dict(y.get(item["id"], {}), media_id=res["media_id"], yukleniyor_at=None, hata=None,
                             at=now().isoformat(), guncel=now().isoformat())
        save_json(HIKAYE, y)
        _veri("push")
        log(f"hikaye {item['id']} -> {res['media_id']}")


FACEBOOK = DATA / "facebook.json"
FB_BASLANGIC = "2026-12-15T12:00"   # owner approved 15 Dec 2026: posts from then on also go to the Facebook page
YORUMLAR = DATA / "yorumlar.json"
YORUM_GUNLUK = 40                    # at most this many answers a day (looks human, stays inside API limits)
IG_KULLANICI = "asirlarin.sesi"


def _izin_bekle(ad, e):
    """A missing Meta permission (owner has to grant it): log it, then try again only the next day."""
    from publish import facebook
    if not facebook.izin_hatasi(e):
        return False
    st = load_json(STATE, {})
    st[f"izin-yok-{ad}"] = now().date().isoformat()
    save_json(STATE, st)
    log(f"{ad}: Meta izni yok, yarın tekrar denenecek ({redact(str(e))[:160]})")
    return True


def _izin_bugun_yok(ad):
    return load_json(STATE, {}).get(f"izin-yok-{ad}") == now().date().isoformat()


def facebook_sync(limit=2):
    """Every Instagram post from FB_BASLANGIC on also goes to the Facebook page as a Reel, once.
    The file is taken from Instagram itself (the stored copy may already be gone after YouTube)."""
    from publish import facebook, instagram
    if _izin_bugun_yok("facebook"):
        return
    q = load_json(QUEUE, [])
    todo = sorted((i for i in q if i.get("state") == "published" and not i.get("test") and i.get("media_id")
                   and i.get("published_at", "") >= FB_BASLANGIC
                   and not load_json(FACEBOOK, {}).get(i["id"], {}).get("video_id")),
                  key=lambda i: (i.get("published_at", ""), int(i.get("part") or 1)))
    if not todo:
        return
    _veri("pull")
    for item in todo[:limit]:
        r = load_json(FACEBOOK, {}).get(item["id"], {})
        at = r.get("yukleniyor_at")
        if r.get("video_id") or r.get("deneme", 0) >= 3 or (at and now() - dt.datetime.fromisoformat(at) < dt.timedelta(hours=2)):
            continue
        f = load_json(FACEBOOK, {})
        f[item["id"]] = dict(r, deneme=r.get("deneme", 0) + 1, yukleniyor_at=now().isoformat(), guncel=now().isoformat())
        save_json(FACEBOOK, f)
        _veri("push")
        out = RUNS / item["date"] / f"slot{item['slot']}" / f"{item['id']}_fb.mp4"
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            desc = item.get("caption", "").replace("profilde", "sayfada")
            # the royalty-free mix (as on YouTube): Instagram's catalogue music and the owner's own songs are not
            # cleared for Facebook, and Rights Manager mutes or blocks such videos (15 Dec 2026, owner: "telif")
            ytv, m = yt_surumu(item)
            if ytv:
                Path(ytv).replace(out)
                s = f" – {m['sanatci']}" if m.get("sanatci") not in (None, "", "Pixabay") else ""
                desc += f"\n\nMüzik: {m['baslik']}{s} (Pixabay)"
            else:
                instagram.download(item["media_id"], out)
            vid = facebook.publish_reel(out, desc)
        except Exception as e:  # noqa: BLE001
            f = load_json(FACEBOOK, {})
            izin = _izin_bekle("facebook", e)
            rec = dict(f.get(item["id"], {}), yukleniyor_at=None, hata=redact(str(e))[:200], guncel=now().isoformat())
            if izin:   # waiting for the owner is not a failed attempt
                rec["deneme"] = max(0, rec.get("deneme", 1) - 1)
            f[item["id"]] = rec
            save_json(FACEBOOK, f)
            _veri("push")
            if not izin:
                log(f"facebook olmadı {item['id']}: {e}")
            return
        finally:
            out.unlink(missing_ok=True)
        f = load_json(FACEBOOK, {})
        f[item["id"]] = dict(f.get(item["id"], {}), video_id=vid, yukleniyor_at=None, hata=None,
                             at=now().isoformat(), guncel=now().isoformat())
        save_json(FACEBOOK, f)
        _veri("push")
        log(f"facebook {item['id']} -> {vid}")


YORUM_ISTEM = """Sen "Asırların Sesi" adlı İslam ve Türk tarihi Instagram hesabının yöneticisisin.
Videonun konusu: {baslik}
Bir izleyici şu yorumu yazdı: "{yorum}"

Kısa, sıcak, saygılı bir Türkçe cevap yaz (en fazla 20 kelime, en fazla 1 emoji). Kurallar:
- Yorum bir soruya cevapsa (videodaki yorum sorusu) cevabı takdir et, bir cümleyle sohbeti sürdür.
- Cevap yorumun türüne uysun: "Âmin" yalnızca yorum bir dua ise ("Allah razı olsun", "Rabbim kabul etsin");
  "Maşallah" yorumuna "Maşallah, ilginize teşekkürler" gibi; kelime-i tevhid/salavata aynı zikirle karşılık ver
  ("Lâ ilâhe illallah 🤲"); kalp/emoji yorumuna kısa teşekkür. Yorumda olmayan şeye cevap uydurma.
- Tarih sorusu soruyorsa yalnızca kesin bildiğin bilgiyle kısaca cevapla; emin değilsen teşekkür et.
- Dinî hüküm/fetva verme, tartışmaya girme, siyaset, mezhep ya da başka millet hakkında taraf tutma.
- Kendini yapay zekâ ya da bot olarak tanıtma ama insan olduğunu da iddia etme; hesap adına konuş.
- Şu durumlarda cevap verme ("atla": true): hakaret, küfür, spam, reklam, bağlantı, siyasi kavga, anlamsız
  karakterler, başka dilde ve anlaşılmaz yorum, yalnızca tek emoji ya da etiket.
Sadece JSON: {{"atla": true|false, "cevap": "..."}}"""


def _yorum_cevabi(baslik, yorum):
    """20 Dec 2026: Claude (the subscription) answers instead of the paid Gemini API."""
    import re as _re
    istem = YORUM_ISTEM.format(baslik=baslik, yorum=yorum[:500].replace('"', "'"))
    r = subprocess.run(["claude", "-p", "--output-format", "json", "--allowedTools", ""], input=istem,
                       capture_output=True, text=True, timeout=180, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError("claude: " + r.stderr[-200:])
    metin = json.loads(r.stdout).get("result", "")
    m = _re.search(r"\{.*\}", metin, _re.S)
    j = json.loads(m.group(0)) if m else {"atla": True}
    cevap = (j.get("cevap") or "").strip()
    if j.get("atla") or not cevap or len(cevap) > 220 or "http" in cevap:
        return None
    return cevap


def yorum_cevapla(gun=14, limit=8):
    """Answer viewers' comments under our recent Reels (15 Dec 2026, owner approved: comments are the signal
    Instagram rewards most and we had 10 in 29 videos). One answer per comment, never to ourselves or replies."""
    from publish import instagram
    if _izin_bugun_yok("yorum"):
        return
    kayit = load_json(YORUMLAR, {})
    bugun = now().date().isoformat()
    if sum(1 for v in kayit.values() if v.get("cevap_id") and v.get("at", "").startswith(bugun)) >= YORUM_GUNLUK:
        return
    since = (now() - dt.timedelta(days=gun)).isoformat()
    items = [i for i in load_json(QUEUE, []) if i.get("state") == "published" and i.get("media_id")
             and not i.get("test") and i.get("published_at", "") >= since]
    yapilan = 0
    for item in sorted(items, key=lambda i: i.get("published_at", ""), reverse=True):
        try:
            yorumlar = instagram.comments(item["media_id"])
        except Exception as e:  # noqa: BLE001
            if not _izin_bekle("yorum", e):
                log(f"yorumlar okunamadı {item['id']}: {e}")
            return
        for c in yorumlar:
            cid = c["id"]
            if (c.get("username") or "").lower() == IG_KULLANICI or cid in kayit:
                continue
            if any((r.get("username") or "").lower() == IG_KULLANICI for r in (c.get("replies") or {}).get("data", [])):
                kayit[cid] = {"cevap_id": "elle", "guncel": now().isoformat()}
                continue
            try:
                cevap = _yorum_cevabi(item.get("title", ""), c.get("text", ""))
            except Exception as e:  # noqa: BLE001
                log(f"yorum cevabı yazılamadı: {e}")
                return
            if not cevap:
                kayit[cid] = {"atla": True, "guncel": now().isoformat()}
                save_json(YORUMLAR, kayit)
                continue
            try:
                rid = instagram.reply(cid, cevap)
            except Exception as e:  # noqa: BLE001
                save_json(YORUMLAR, kayit)
                if not _izin_bekle("yorum", e):
                    log(f"yorum cevaplanamadı {cid}: {e}")
                return
            kayit[cid] = {"cevap_id": rid, "video": item["id"], "yorum": c.get("text", "")[:200], "cevap": cevap,
                          "at": now().isoformat(), "guncel": now().isoformat()}
            save_json(YORUMLAR, kayit)
            log(f"yorum cevaplandı ({item['id']}): {cevap}")
            yapilan += 1
            if yapilan >= limit:
                return
    save_json(YORUMLAR, kayit)


def copyright_watch():
    """After each post: read Instagram's copyright scan. A song that gets matched is taken out of the
    library (so the account does not pile up strikes) and the owner is told on Telegram."""
    from media import mix
    from publish import instagram
    q = load_json(QUEUE, [])
    changed = False
    for it in q:
        if it.get("state") != "published" or not it.get("media_id") or it.get("copyright"):
            continue
        if it.get("published_at", "") < (now() - dt.timedelta(days=3)).isoformat():
            it["copyright"] = {"status": "skipped"}
            changed = True
            continue
        try:
            status, matches = instagram.copyright_check(it["media_id"])
        except Exception as e:  # noqa: BLE001
            log(f"copyright check failed {it['id']}: {e}")
            continue
        if status != "complete":
            continue
        it["copyright"] = {"status": status, "matches": matches, "checked": now().isoformat()}
        changed = True
        if not matches:
            continue
        music = it.get("music") or {}
        actions = sorted({a.get("action", "") for m in matches
                          for a in (m.get("owner_copyright_policy") or {}).get("actions", [])} - {""})
        who = ", ".join(sorted({m.get("author", "") for m in matches} - {""})) or "bilinmiyor"
        lib = load_json(mix.EMBED, [])
        for m in lib:
            if m["audio_id"] == music.get("audio_id"):
                m["approved"] = False
                m["blocked"] = {"by": who, "actions": actions, "video": it["id"], "at": now().isoformat()}
        save_json(mix.EMBED, lib)
        notify(f"⚠️ <b>Telif uyarısı</b>: {it['title']}\nHak sahibi: {who}\nInstagram'ın işlemi: "
               f"{', '.join(actions) or 'eşleşme bildirildi'}\n🎵 '{music.get('title', '?')}' kütüphaneden çıkarıldı, "
               "bir daha kullanılmayacak.\n{it.get('permalink', '')}")
        log(f"copyright match on {it['id']}: {who} {actions}; removed {music.get('title')}")
    if changed:
        save_json(QUEUE, q)


def record_history(item):
    hist = load_json(HISTORY, [])
    meta = item.get("script_meta", {})
    hist.append({"date": item["date"], "slot": item["slot"], "series_id": item["series_id"], "part": item["part"],
                 "title": meta.get("title"), "category": item["plan"].get("category"), "era": item["plan"].get("era"),
                 "hook_type": meta.get("hook_type"), "structure": meta.get("structure"),
                 "palette": meta.get("palette"), "mood": meta.get("mood"),
                 "music_id": (item.get("music") or {}).get("audio_id"),
                 "music_start": (item.get("music") or {}).get("start"), "media_id": item.get("media_id")})
    save_json(HISTORY, hist)
    series = load_json(SERIES, {})
    s = series.get(item["series_id"])
    if s:
        s["done"] = max(s["done"], item["part"])
        s["summaries"][str(item["part"])] = meta.get("summary", "")
        save_json(SERIES, series)
    lib = load_json(LIBRARY, [])
    for m in lib:
        if item.get("music") and m["audio_id"] == item["music"]["audio_id"]:
            m["uses"] += 1
    save_json(LIBRARY, lib)


# ------------------------------------------------------------------ analytics
def analytics():
    from publish import instagram
    q = load_json(QUEUE, [])
    data = load_json(INSIGHTS, {"videos": {}, "summary": []})
    for item in q:
        if item.get("state") != "published":
            continue
        age_h = (now() - dt.datetime.fromisoformat(item["published_at"])).total_seconds() / 3600
        rec = data["videos"].setdefault(item["media_id"], {"title": item["title"], "plan": item["plan"],
                                                            "meta": item.get("script_meta")})
        for mark in (24, 72):
            if age_h >= mark and str(mark) not in rec:
                try:
                    rec[str(mark)] = instagram.insights(item["media_id"])
                except Exception as e:
                    log(f"insights failed {item['media_id']}: {e}")
    rows = []
    for mid, rec in data["videos"].items():
        m = rec.get("72") or rec.get("24")
        if m:
            reach = max(m.get("reach") or 1, 1)
            rows.append({"title": rec["title"], "category": rec["plan"].get("category"),
                         "hook": (rec.get("meta") or {}).get("hook_type"), "views": m.get("views"),
                         "avg_watch_s": round((m.get("ig_reels_avg_watch_time") or 0) / 1000, 1),
                         "shares_per_reach": round((m.get("shares") or 0) / reach, 4),
                         "saves_per_reach": round((m.get("saved") or 0) / reach, 4)})
    data["summary"] = rows[-30:]
    save_json(INSIGHTS, data)
    log(f"analytics: {len(rows)} videos")
    if now().weekday() == 6 and rows:
        best = sorted(rows, key=lambda r: r["views"] or 0, reverse=True)[:3]
        notify("📊 <b>Haftalık özet</b>\n" + "\n".join(
            f"• {r['title']}: {r['views']} izlenme, ort. {r['avg_watch_s']} sn" for r in best))


# ------------------------------------------------------------------ health & watchdog
STATE = DATA / "state.json"
LOCK = DATA / ".produce.lock"


def health_report(send=True):
    """Check every external dependency; return list of problems (and notify)."""
    problems, info = [], []
    try:
        from publish import instagram
        qd = instagram.quota()
        info.append(f"Instagram: bağlı, bugünkü kota {qd.get('quota_usage', 0)}/100")
    except Exception as e:
        problems.append(f"Instagram bağlantısı: {redact(str(e))[:120]}")
    try:
        from media import voice
        left, reset = voice.subscription()
        info.append(f"ElevenLabs: {left:,} kredi kaldı (yenilenme {reset:%d.%m})" if reset else f"ElevenLabs: {left:,} kredi")
        info.append(bank_status())
        nxt = [(now().date() + dt.timedelta(k)).isoformat() for k in range(3)]
        need = sum(1 for d in nxt for sl in planned_slots(d) if not (RUNS / d / f"slot{sl}" / "voice.mp3").exists())
        if left < need * VOICE_CREDITS:
            problems.append(f"ElevenLabs kredisi önümüzdeki 3 günün seslerine yetmiyor ({left:,} kredi)")
    except Exception as e:
        problems.append(f"ElevenLabs: {redact(str(e))[:120]}")
    try:
        from media import gemini
        spend = load_json(DATA / "spend.json", {}).get(now().strftime("%Y-%m"), {})
        from media import budget
        info.append(f"Gemini bu ay: görsel ${spend.get('image', 0):.2f}, canlı sahne ${spend.get('video', 0):.2f}")
        info += budget.status_lines()
        if False and budget.gemini_left() < 4:   # 20 Dec 2026: pictures no longer use Gemini
            problems.append(f"Gemini bakiyesi azaldı (≈${budget.gemini_left():.2f}). Bitince görsel üretilemez.")
    except Exception as e:
        problems.append(f"Gemini: {redact(str(e))[:120]}")
    if now().date() >= dt.date(2026, 12, 19):
        info.append("Hatırlatma: Instagram görünen adı artık 'Asırların Sesi' yapılabilir (Claude'a söyle).")
    meta_exp = dt.date(2027, 3, 5)
    days = (meta_exp - now().date()).days
    if days <= 14:
        problems.append(f"Meta veri erişimi {days} gün içinde yenilenmeli (Graph API Explorer)")
    # 15 Dec 2026 (owner: one month with no trouble): the script writer, YouTube and the plan horizon too
    try:
        r = subprocess.run(["claude", "-p", "Sadece OK yaz."], capture_output=True, text=True, timeout=180)
        if r.returncode != 0 or "OK" not in r.stdout:
            raise RuntimeError((r.stderr or r.stdout).strip()[:120] or f"çıkış {r.returncode}")
        info.append("Claude (senaryo yazarı): çalışıyor")
    except Exception as e:  # noqa: BLE001
        problems.append(f"Claude çalışmıyor; senaryo ve plan yazılamaz: {redact(str(e))[:120]}")
    if youtube_hazir():
        try:
            from publish import youtube
            youtube.access_token()
            info.append("YouTube: bağlı")
        except Exception as e:  # noqa: BLE001
            problems.append(f"YouTube bağlantısı: {redact(str(e))[:120]}")
    plan = load_json(PLAN, {"slots": []})
    last = max((s["date"] for s in plan["slots"]), default="")
    info.append(f"Plan son tarihi: {last or 'yok'}")
    if not last or last < (now().date() + dt.timedelta(days=2)).isoformat():
        problems.append(f"Plan {last or 'yok'} tarihinde bitiyor; yeni hafta planlanamamış olabilir")
    if send and problems:
        notify("🚨 <b>Sistem uyarısı</b>\n" + "\n".join(f"• {p}" for p in problems))
    return problems, info


BANK = DATA / "bank.json"
BANK_PER_DAY = 5          # voices recorded in advance per day
CLOUD_BANK_PER_DAY = 4    # 15 Dec 2026 owner: spend the ElevenLabs credits before the 5 Jan reset (repo is public: no minute limit)
VOICE_CREDITS = 1700      # one complete-event video (Dec 2026: 1,450-1,800 characters; eleven_v3 ≈ 1 credit per character)


JOBS = []  # cloud mode: heavy work queued here and run in this same process after tick


def _spawn(*args):
    """Run heavy work in its own process so tick (publishing) never waits for it.
    In the cloud there is no background: queue it for the end of this run."""
    if CLOUD:
        JOBS.append(list(args))
        return
    with open(RUNS / "launchd.log", "a") as out:
        subprocess.Popen(["/usr/bin/caffeinate", "-i", sys.executable, str(Path(__file__).resolve()), *args],
                         cwd=str(ROOT), stdout=out, stderr=subprocess.STDOUT, start_new_session=True)


def run_jobs():
    while JOBS:
        cmd, *args = JOBS.pop(0)
        try:
            if cmd == "produce-due":
                produce_due(args)
            elif cmd == "redo":
                redo(args[0])
            elif cmd == "bank":
                voice_bank(CLOUD_BANK_PER_DAY if CLOUD else BANK_PER_DAY)
        except Exception as e:
            log(f"job {cmd} FAILED: {e}\n{traceback.format_exc()[-1500:]}")
            notify(f"🚨 <b>Hata</b> ({cmd}): {redact(str(e))[:300]}")


# ------------------------------------------------------------------ video storage (cloud)
ASSET_TAG = "videolar"


def _gh(*args, check=True):
    """gh release …; media goes up encrypted and comes down decrypted (kasa.py: the repo is public)."""
    args = list(args)
    if args and args[0] == "upload":
        import kasa
        import tempfile
        tmpd = Path(tempfile.mkdtemp())
        args = [kasa.sifreli_kopya(a, tmpd / Path(a).name) if i >= 2 and Path(str(a)).is_file() else a
                for i, a in enumerate(args)]
        args = [str(a) for a in args]
    r = subprocess.run(["gh", "release", *args], cwd=ROOT, capture_output=True, text=True, check=check)
    if args and args[0] == "download" and r.returncode == 0 and "-p" in args and "-D" in args:
        import kasa
        f = Path(args[args.index("-D") + 1]) / args[args.index("-p") + 1]
        if f.exists():
            kasa.coz(f)
    return r


def asset_put(path, name, tag=ASSET_TAG):
    """Keep a file between cloud runs (release asset, encrypted by _gh)."""
    if _gh("view", tag, check=False).returncode != 0:
        _gh("create", tag, "--title", f"{tag} (otomatik)", "--notes", "Otomasyonun sakladığı dosyalar")
    tmp = Path(path).with_name(name)
    if tmp != Path(path):
        import shutil
        shutil.copy(path, tmp)
    for attempt in range(4):  # GitHub uploads sometimes drop: retry
        r = _gh("upload", tag, str(tmp), "--clobber", check=False)
        if r.returncode == 0:
            return
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"asset upload failed: {name}: {r.stderr[-200:]}")


def asset_del(name, tag=ASSET_TAG):
    _gh("delete-asset", tag, name, "-y", check=False)


def voice_video(item):
    """The narrated video without music (for re-mixing when the owner changes the music)."""
    run = RUNS / item["date"] / f"slot{item['slot']}"
    for p in (run / "reel_voice.mp4", run / "reel_voice_ig0.mp4"):
        if p.exists():
            return p
    name = f"{item['id']}_voice.mp4"
    run.mkdir(parents=True, exist_ok=True)
    _gh("download", ASSET_TAG, "-p", name, "-D", str(run), "--clobber")
    (run / name).rename(run / "reel_voice_ig0.mp4")
    return run / "reel_voice_ig0.mp4"


def apply_music(item, music):
    """Mix `music` under the narration and store the result where publishing will look for it."""
    from media import mix
    from publish import instagram
    voice = voice_video(item)
    music = _sus_tasi(item, music)
    run = voice.parent
    out = run / ("reel.mp4" if voice.name == "reel_voice.mp4" else "reel_ig0.mp4")
    mix.mix(voice, music, out, sfx=item.get("sfx"))
    item["music"] = dict(music, embedded=True)
    item.pop("pending_container", None)  # an earlier upload has the old music
    if item.get("video_asset"):  # the Mac bot remixes too: the cloud must publish the new mix, not the stored old one
        asset_put(instagram.hd_kopya(out), item["video_asset"])
    return out


def local_video(item):
    """The file to upload, always this item's OWN video (7 Dec 2026: a run folder shared by two series held
    another video's reel_ig0.mp4, and Alparslan 1/3 went out with Hz. Ömer's picture).
    Order: the stored asset (name = item id) -> this item's own master if its path is recorded."""
    run = RUNS / item["date"] / f"slot{item['slot']}"
    if item.get("video_asset"):
        own = run / f"{item['id']}__yayin.mp4"
        if not own.exists():
            run.mkdir(parents=True, exist_ok=True)
            got = run / item["video_asset"]
            got.unlink(missing_ok=True)
            _gh("download", ASSET_TAG, "-p", item["video_asset"], "-D", str(run), "--clobber")
            got.rename(own)
        return str(own)
    p = ROOT / item["video"]  # local-only item (no stored asset): its recorded master
    if p.exists():
        return str(p)
    raise FileNotFoundError(f"video yok: {item['id']}")


def _lock(path=None):
    import fcntl
    fh = open(path or LOCK, "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fh
    except BlockingIOError:
        fh.close()
        return None


def produce_due(dates):
    fh = _lock()
    if not fh:
        log("produce already running")
        return
    with fh:
        for d in dates:
            _produce_missing(dt.date.fromisoformat(d) if isinstance(d, str) else d)


def uret_elle(tarih):
    """Make a day's videos that were NEVER made because the attempt limit filled up (run by hand only).
    A video that is in the queue or stored as an asset is left alone (never made twice)."""
    fh = _lock()
    if not fh:
        log("produce already running")
        return
    with fh:
        _veri("pull")
        date, have = dt.date.fromisoformat(tarih), _assets()
        for s in planned_slots(tarih):
            iid = item_id_for(date, s)
            if f"{iid}.mp4" in have or any(i["id"] == iid for i in load_json(QUEUE, [])):
                log(f"uret-elle: {iid} zaten var, atlandı")
                continue
            produce(date, (s,), elle=True)


def yeniden_kur(ids):
    """By hand only: render waiting videos again (same script, voice and pictures) after a render fix,
    e.g. the split figures and the jumping camera of 20-23 Dec 2026. ids: "ID1,ID2"."""
    for iid in [x.strip() for x in ids.split(",") if x.strip()]:
        resim_yenile(iid, kur=True)
        _veri("push")


def resim_yenile(item_id, kur=False):
    """By hand only (owner, 23 Dec 2026): a waiting video whose scenes repeat one picture is rendered again with
    new pictures, the same script and the same voice. The old video stays if anything fails."""
    from publish import telegram
    fh = _lock()
    if not fh:
        log("produce already running")
        return
    with fh:
        _veri("pull")
        item = next((i for i in load_json(QUEUE, []) if i["id"] == item_id), None)
        if not item or item.get("state") not in ("approved", "sent"):
            log(f"resim-yenile: {item_id} yayın bekleyen bir video değil")
            return
        yayin = dt.datetime.fromisoformat(item["publish_at"]).replace(tzinfo=now().tzinfo)
        if now() > yayin - dt.timedelta(minutes=105):   # the watcher uploads 50 minutes before
            log(f"resim-yenile: {item_id} yayına az kaldı, dokunulmadı")
            return
        if uretim_baslat(item_id, elle=True):
            return
        try:
            yeni = produce_one(dt.date.fromisoformat(item["date"]), item["slot"], item_id=item_id, koru="kur" if kur else True)
        except Exception as e:  # noqa: BLE001
            log(f"resim-yenile {item_id} FAILED: {e}\n{traceback.format_exc()[-1500:]}")
            uretim_bitti(item_id, False, str(e))
            return
        yeni["reset_at"] = now().isoformat()
        try:
            yeni = telegram.send_for_approval(yeni)
            _uretim_yaz(item_id, onizleme_msg=yeni["tg_message_id"])
        except Exception as e:  # noqa: BLE001  a lost preview must not keep the video from airing
            log(f"önizleme gönderilemedi: {redact(str(e))[:200]}")
            yeni["state"] = "sent"
        yeni = oto_onay(yeni)
        save_json(QUEUE, [yeni if i["id"] == item_id else i for i in load_json(QUEUE, [])])
        kayit_sakla(yeni)
        uretim_bitti(item_id, True)
        log(f"resim-yenile bitti: {item_id} ({yeni['state']})")


def _produce_missing(date):
    if True:  # kept indentation
        missing = [s for s in planned_slots(date.isoformat()) if not any(
            i["date"] == date.isoformat() and i["slot"] == s and not i.get("test") for i in load_json(QUEUE, []))]
        if missing:
            # never re-make a stored video (repair its record) or one that hit the attempt limit / is being made
            have = _assets()
            _veri("pull")
            for s in list(missing):
                iid = item_id_for(date, s)
                if f"{iid}.mp4" in have:
                    missing.remove(s)
                    if not kayit_onar(iid, have):
                        r = load_json(URETIM, {}).get(iid, {})
                        if not r.get("uyari"):
                            _uretim_yaz(iid, uyari=now().isoformat())
                            notify(f"🛑 {iid}: video var ama kuyruk kaydı yok. Yeniden üretilmiyor, elle bakılmalı.")
                        log(f"produce {date}: {iid} asset var, kayıt yok; yeniden üretilmiyor")
                elif uretim_engeli(iid):
                    missing.remove(s)
                    log(f"produce {date}: {iid} atlandı: {uretim_engeli(iid)}")
        if missing:
            notify(f"🎬 {date:%d.%m} videoları üretiliyor ({len(missing)} adet)…")
            produce(date, tuple(missing))


def LOCK_BUSY():
    fh = _lock()
    if fh:
        fh.close()
        return False
    return True


def voice_bank(limit=BANK_PER_DAY):
    """Use ElevenLabs credits before the monthly reset: write, fact-check and voice upcoming episodes
    in advance (images/video are made later, near the air date). Keeps enough credits for every
    in-cycle episode that has no voice yet."""
    from media import voice
    fh = _lock()
    if not fh:
        log("bank: production running, later")
        return 0
    with fh:
        save_json(BANK, dict(load_json(BANK, {}), date=now().date().isoformat()))
        today = now().date()
        done, d = 0, today + dt.timedelta(days=2)   # today/tomorrow: normal production
        left, reset = voice.subscription()

        def unvoiced(day):  # unplanned days: one series a day, ≈ 2 videos
            sl = planned_slots(day.isoformat())
            pl = {str(s["slot"]): s for s in load_json(PLAN, {"slots": []})["slots"] if s["date"] == day.isoformat()}
            hazir = {i["slot"] for i in load_json(QUEUE, []) if i["date"] == day.isoformat()}   # already a video
            return sum(1 for x in sl if x not in hazir
                       and not ses_hazir(RUNS / day.isoformat() / f"slot{x}", pl[x])) if sl else 2
        while done < limit and d <= today + dt.timedelta(days=75):
            plan = load_json(PLAN, {"slots": []})
            if not any(s["date"] == d.isoformat() for s in plan["slots"]):
                last = max(s["date"] for s in plan["slots"])
                plan_week(dt.date.fromisoformat(last) + dt.timedelta(days=1), quiet=True)
            slots = planned_slots(d.isoformat())
            if not slots:
                log(f"bank: no plan for {d}")
                break
            stop = False
            for slot in slots:
                if done >= limit:
                    break
                run = RUNS / d.isoformat() / f"slot{slot}"
                sp = slot_plan(d, slot)
                if ses_hazir(run, sp) or any(i["date"] == d.isoformat() and i["slot"] == slot for i in load_json(QUEUE, [])):
                    continue
                left, reset = voice.subscription()
                if not reset:
                    stop = True
                    break
                unvoiced_in_cycle = sum(unvoiced(today + dt.timedelta(k)) for k in range((reset - today).days))
                spare = left - unvoiced_in_cycle * VOICE_CREDITS - 2500   # owner: end the cycle near 0 (one redo kept)
                if left < VOICE_CREDITS + 1000 or (d >= reset and spare < VOICE_CREDITS):
                    log(f"bank: stop at {d} (left {left}, spare {spare})")
                    stop = True
                    break
                run.mkdir(parents=True, exist_ok=True)
                script = get_script(sp, run)
                record_voice(script, run)
                done += 1
                log(f"bank: voiced {d} slot{slot} ({sp['series_title']} {sp['part']}/{sp['parts']})")
            if stop:
                break
            d += dt.timedelta(days=1)
        b = load_json(BANK, {})
        b["voiced_total"] = b.get("voiced_total", 0) + done
        save_json(BANK, b)
        return done


def bank_status():
    voiced = sorted(p.parent.parent.name for p in RUNS.glob("20*/slot*/voice.mp3"))
    future = [v for v in voiced if v > now().date().isoformat()]
    return f"Ses bankası: {len(future)} bölümün sesi hazır" + (f" ({future[-1][8:]}.{future[-1][5:7]}'e kadar)" if future else "")


def tick():
    """Run every 10 min and at login/wake: do whatever is due. Safe to run repeatedly."""
    st = load_json(STATE, {})
    t = now()
    today = t.date().isoformat()

    # 1) publishing: due slots whose time has passed and are not yet handled
    for slot in SLOTS:
        hhmm = slot_time(slot)
        key = f"pub-{today}-{slot}"
        if t.strftime("%H:%M") >= hhmm and not st.get(key):
            st[key] = t.isoformat()
            save_json(STATE, st)
            publish_slot(slot)

    # 1b) late approvals: approved after its time passed -> publish now (10:00-22:30, 2h gap between posts)
    last_pub = max((i.get("published_at", "") for i in load_json(QUEUE, [])), default="")
    gap_ok = not last_pub or (t - dt.datetime.fromisoformat(last_pub)).total_seconds() > 7200
    late = [i for i in load_json(QUEUE, []) if i["state"] == "approved" and not i.get("test") and not yayin_bekliyor(i)
            and i.get("retry_after", "") <= t.isoformat()
            and bolum_zamani(i) <= t]
    # a series cut short by a failed upload continues at once (8 Dec 2026: Mus'ab 2/2 waited 2 h for the gap)
    q_all = load_json(QUEUE, [])
    cont = late and any(j.get("series_id") == late[0].get("series_id") and j["state"] == "published"
                        for j in q_all if late[0].get("series_id"))
    if late and (gap_ok or cont) and "10:00" <= t.strftime("%H:%M") <= "22:30":
        publish_slot(late[0]["slot"], dt.date.fromisoformat(late[0]["date"]))

    # 1c) test-upload the coming days' videos to Instagram (17 Dec 2026)
    try:
        ig_prova()
    except Exception as e:  # noqa: BLE001
        log(f"ig prova failed: {e}")
    # 1d) alarm: a video still not out 40 min after its time
    try:
        q_all = load_json(QUEUE, [])
        for i in q_all:
            if i.get("test") or i["state"] != "approved" or i.get("gec_alarm"):
                continue
            at = bolum_zamani(i)
            if dt.timedelta(minutes=40) < t - at < dt.timedelta(hours=20):
                i["gec_alarm"] = t.isoformat()
                save_json(QUEUE, q_all)
                notify(f"🚨 <b>{i['title']}</b> {at:%H:%M} yayınına çıkamadı; yeniden deniyorum "
                       f"(deneme {i.get('publish_tries', 0)}). Gerekirse iki bölüm hâlinde çıkacak.")
    except Exception as e:  # noqa: BLE001
        log(f"gecikme alarmı failed: {e}")

    if CLOUD and not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):  # writing needs Claude: wait for the key
        if st.get("noclaude") != today:
            st["noclaude"] = today
            save_json(STATE, st)
            notify("⚠️ Bulutta Claude anahtarı eksik: yayın ve onaylar çalışıyor, yeni video üretimi bekliyor.")
        return

    if st.get("uretim_durdu"):  # owner paused new videos (narration being reworked); publishing goes on
        return

    # 2) weekly plan: keep at least 3 days ahead
    plan = load_json(PLAN, {"slots": []})
    last = max((s["date"] for s in plan["slots"]), default="")
    if last < (t.date() + dt.timedelta(days=3)).isoformat() and st.get("plan-try") != today:
        st["plan-try"] = today
        save_json(STATE, st)
        plan_week(dt.date.fromisoformat(last) + dt.timedelta(days=1) if last >= today else t.date())

    # 3) production: as soon as the Mac is on, make tomorrow's videos (and today's if missing)
    due = []
    for d in (t.date(), t.date() + dt.timedelta(days=1), t.date() + dt.timedelta(days=2)):   # 15 Dec 2026: a day of slack
        if d == t.date() and t.strftime("%H:%M") >= SLOTS["2"]:
            continue
        key = f"prod-{d.isoformat()}"
        tries = st.get(key, 0)
        have = [i for i in load_json(QUEUE, []) if i["date"] == d.isoformat() and not i.get("test")]
        planned = [s for s in load_json(PLAN, {"slots": []})["slots"] if s["date"] == d.isoformat()]
        # 24 Dec 2026: runs that only met a waiting video (empty picture quota) used up the 3 tries and the day was
        # never made. They no longer count; the real limit is per video (uretim_engeli: MAX_DENEME, KOTA_HAKKI)
        yapilir = [s for s in planned if not any(i["slot"] == str(s["slot"]) for i in have)
                   and not uretim_engeli(item_id_for(d, str(s["slot"])))]
        if yapilir and tries < 12:
            st[key] = tries + 1
            save_json(STATE, st)
            due.append(d.isoformat())
    if due:
        _spawn("produce-due", *due)
    # 3b) voice bank: once a day when nothing else is due, record upcoming voices before the credits reset
    elif load_json(BANK, {}).get("date") != today and not LOCK_BUSY():
        _spawn("bank")

    # 3c) copyright scan of recent posts (Instagram finishes it within minutes to hours)
    try:
        copyright_watch()
    except Exception as e:  # noqa: BLE001
        log(f"copyright watch failed: {e}")

    # 3c2) weekly: tell the owner when our followers are online (the publish time stays)
    if t.weekday() == 0 and st.get("saat-analizi") != today:
        st["saat-analizi"] = today
        save_json(STATE, st)
        try:
            saat_analizi()
        except Exception as e:  # noqa: BLE001
            log(f"saat analizi olmadı: {e}")

    # 3d) Instagram story for each new series (before YouTube: the stored copy is deleted after that upload)
    try:
        hikaye_sync()
    except Exception as e:  # noqa: BLE001
        log(f"hikaye sync failed: {e}")

    # 3d2) Facebook page Reels and answers to comments (15 Dec 2026, owner approved; wait for the Meta permission)
    try:
        facebook_sync()
    except Exception as e:  # noqa: BLE001
        log(f"facebook sync failed: {e}")
    try:
        yorum_cevapla()
    except Exception as e:  # noqa: BLE001
        log(f"yorum cevaplama olmadı: {e}")

    # 3d3) one-month report to Telegram (snapshot now, report on RAPOR_TARIHI)
    try:
        aylik_rapor()
    except Exception as e:  # noqa: BLE001
        log(f"aylık rapor olmadı: {e}")

    # 3e) YouTube Shorts: every new Instagram post also goes to the YouTube channel
    try:
        youtube_sync()
    except Exception as e:  # noqa: BLE001
        log(f"youtube sync failed: {e}")

    # 4) analytics once a day after 22:00 (or the next time the Mac is on)
    if st.get("analytics") != today and t.hour >= 22 or st.get("analytics", "") < (t.date() - dt.timedelta(days=1)).isoformat():
        st["analytics"] = today
        save_json(STATE, st)
        analytics()

    # 5) daily health check (once per day)
    if st.get("health") != today:
        st["health"] = today
        save_json(STATE, st)
        health_report()


# ------------------------------------------------------------------ bot
HELP = ("<b>Komutlar</b>\n/durum – son videoların durumu\n/plan – önümüzdeki yayınlar\n"
        "/saglik – sistem kontrolü (krediler, bağlantılar)\n/uret – yarının videolarını şimdi üret\n"
        "/log – son hata kayıtları\n/yardim – bu liste")


def _bot_handlers():
    from publish import telegram

    def on_music(item):
        """Remix the video with another track and send the new version (the owner hears it before approving)."""
        from media import mix
        tried = item.setdefault("music_tried", [])
        cur = (item.get("music") or {}).get("audio_id")
        if cur and cur not in tried:
            tried.append(cur)
        new = mix.pick(item.get("script_meta", {}).get("mood", "huzun"), exclude=tried)
        if not new:
            return item.get("music")
        tried.append(new["audio_id"])
        out = apply_music(item, new)
        try:
            telegram.send_remixed(item, out)
        except Exception as e:
            log(f"remix preview failed: {e}")
        return item["music"]

    def spawn(*args):
        if CLOUD:
            JOBS.append(list(args))
            return
        subprocess.Popen([sys.executable, str(ROOT / "huzur.py"), *args], cwd=ROOT,
                         stdout=open(RUNS / "spawn.log", "a"), stderr=subprocess.STDOUT)

    def on_redo(item):
        spawn("redo", item["id"])

    def on_text(text):
        t = text.strip().lower().split("@")[0]
        if t in ("/durum", "durum"):
            q = load_json(QUEUE, [])[-6:]
            telegram.send_text("\n".join(f"{i['slot_label']} · {i['title']} → {i['state']}" for i in q) or "Kuyruk boş")
        elif t == "/plan":
            plan = load_json(PLAN, {"slots": []})
            today = now().date().isoformat()
            telegram.send_text("\n".join(f"{s['date'][5:]} {bolum_zamani(s):%H:%M} · {s['series_title']} "
                                         f"{s['part']}/{s['parts']}" for s in plan["slots"] if s["date"] >= today)
                               or "Plan yok")
        elif t == "/saglik":
            problems, info = health_report(send=False)
            telegram.send_text(("✅ Her şey yolunda\n" if not problems else
                                "🚨 Sorunlar:\n" + "\n".join(f"• {p}" for p in problems) + "\n\n")
                               + "\n".join(info))
        elif t == "/uret":
            q = load_json(QUEUE, [])
            todo = [now().date() + dt.timedelta(days=k) for k in range(1, 4)]
            todo = [d for d in todo if sum(1 for i in q if i["date"] == d.isoformat() and not i.get("test")) < 2]
            if not todo:
                telegram.send_text("✅ Önümüzdeki 3 günün videoları zaten hazır.")
            else:
                telegram.send_text(f"🎬 {todo[0]:%d.%m} videoları üretiliyor (~20–30 dk), hazır olunca gelecek.")
                spawn("produce-due", todo[0].isoformat())
        elif t == "/log":
            lines = [l for l in LOG.read_text().splitlines() if "FAIL" in l or "error" in l.lower()][-8:] \
                if LOG.exists() else []
            telegram.send_text("\n".join(l[:200] for l in lines) or "Hata kaydı yok 👍")
        else:
            telegram.send_text(HELP)

    return on_music, on_redo, on_text


def run_bot():
    """Mac: answers Telegram instantly while the Mac is awake and shares every change with the cloud."""
    from publish import telegram
    from tools import veri_esitle
    log("bot started")
    telegram.poll_forever(*_bot_handlers(), before=veri_esitle.pull,
                          after=lambda: veri_esitle.push("telegram (Mac)"))


def selftest():
    """Check the cloud runner without touching Telegram or Instagram posts."""
    import shutil
    from media import render
    print("ffmpeg:", bool(shutil.which("ffmpeg")), "| font:", render.FONT_PATH, Path(render.FONT_PATH).exists())
    r = subprocess.run(["claude", "--version"], capture_output=True, text=True)
    print("claude:", r.stdout.strip() or r.stderr.strip()[:100])
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        r = subprocess.run(["claude", "-p", "--output-format", "json", "2+2 kaç? Sadece sayı."],
                           capture_output=True, text=True, timeout=300)
        try:
            j = json.loads(r.stdout); print("claude sonuç:", r.returncode, j.get("is_error"), redact(str(j.get("result")))[:300], j.get("subtype"))
        except Exception:
            print("claude ham:", r.returncode, redact(r.stdout)[-300:], redact(r.stderr)[:300])
        from agents.llm import run_role
        try:
            print("claude rol testi:", run_role("_test", '{"soru": "2+2"}', timeout=300))
        except Exception as e:
            print("claude rol testi HATA:", str(e)[:200])
    else:
        print("claude anahtarı: YOK")
    item = next((i for i in load_json(QUEUE, []) if i.get("video_asset") and i.get("state") in ("approved", "sent")),
                None)   # published videos' copies are deleted after posting
    if item:
        print("video deposu:", local_video(item))
    try:  # music: download a track from storage and mix it under a stored narration
        from media import mix
        it = next(i for i in load_json(QUEUE, []) if i["id"] == "2026-12-06-1")
        v = voice_video(it)
        out = mix.mix(v, mix.library()[0], v.with_name("selftest_mix.mp4"))
        print("müzik karıştırma:", out.name, round(mix.duration(out), 1), "sn")
    except Exception as e:
        print("müzik karıştırma HATA:", str(e)[:200])
    problems, info = health_report(send=False)
    print("sorunlar:", problems)
    print("\n".join(info))


def cloud_run():
    """One GitHub Actions run: answer Telegram, do what is due, run queued heavy work."""
    from publish import telegram
    n = telegram.poll_once(*_bot_handlers())
    if n:
        log(f"cloud: {n} telegram updates")
    run_jobs()
    tick()
    run_jobs()
    try:
        bekci_kur()
    except Exception as e:  # noqa: BLE001
        log(f"bekçi kurulamadı: {e}")
    if LOG.exists():  # keep the committed log small
        lines = LOG.read_text().splitlines()[-3000:]
        LOG.write_text("\n".join(lines) + "\n")


def redo(item_id):
    from publish import telegram
    q = load_json(QUEUE, [])
    item = next(i for i in q if i["id"] == item_id)
    date = dt.date.fromisoformat(item["date"])
    if uretim_baslat(item_id, elle=True):  # being made elsewhere right now
        return
    try:
        new = produce_one(date, item["slot"], test=item.get("test", False), item_id=item_id)
    except Exception as e:
        uretim_bitti(item_id, False, str(e))
        raise
    # a redo is a deliberate reset: the new record must beat the old one (even "published") when data merges
    new["reset_at"] = now().isoformat()
    if item.get("state") == "published":
        new["onceki_yayin"] = item.get("permalink")  # the old post stays online until the owner deletes it
    new = telegram.send_for_approval(new)  # the owner asked for it: a new preview is expected
    _uretim_yaz(item_id, onizleme_msg=new["tg_message_id"])
    uretim_bitti(item_id, True)
    kayit_sakla(new)
    q = load_json(QUEUE, [])
    for i, x in enumerate(q):
        if x["id"] == item_id:
            q[i] = new
    save_json(QUEUE, q)


def kod_test():
    """Code scenes work here (cloud: Node, hyperframes, Chrome)? Renders one map and one number card to a temp
    folder; prints the result and exits 1 on failure (no Telegram alarm: nothing is published)."""
    import tempfile
    import time
    from media import kod_sahne
    samples = [{"tur": "harita", "baslik": "Deneme", "alt": "1516 – 1517",
                "noktalar": [{"ad": "İstanbul", "yil": "", "lon": 28.98, "lat": 41.01},
                             {"ad": "Mercidabık", "yil": "1516", "lon": 37.32, "lat": 36.53},
                             {"ad": "Kahire", "yil": "1517", "lon": 31.24, "lat": 30.04}]},
               {"tur": "sayi", "ust": "Deneme", "sayi": 1453, "birim": "", "alt": "29 Mayıs"}]
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        for k in samples:
            t0 = time.time()
            try:
                out = kod_sahne.make_clip(k, Path(tmp) / f"{k['tur']}.mp4", 6)
                msg = f"kodtest {k['tur']}: tamam, {kod_sahne._duration(out):.1f} sn klip, {time.time() - t0:.0f} sn sürdü"
            except Exception as e:  # noqa: BLE001
                ok, msg = False, f"kodtest {k['tur']}: HATA {e}"
            log(msg)
            print(msg)
    if not ok:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("arg", nargs="?")
    ap.add_argument("more", nargs="*")
    ap.add_argument("--date")
    ap.add_argument("--slot")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--ahead", type=int, default=0, help="produce for N days later")
    a = ap.parse_args()
    date = dt.date.fromisoformat(a.date) if a.date else now().date() + dt.timedelta(days=a.ahead)
    cmds = {
        "plan-week": lambda: plan_week(date),
        "produce": lambda: produce(date, (a.slot,) if a.slot else ("1", "2"), test=a.test),
        "publish": lambda: publish_slot(a.arg),
        "publish-item": lambda: publish_item(a.arg),
        "bot": run_bot,
        "analytics": analytics,
        "redo": lambda: redo(a.arg),
        "hd-dene": lambda: [hd_dene(x) for x in a.arg.split(",")],
        "bekle": lambda: bekle(a.arg),
        "zamanli": lambda: zamanli(a.arg),
        "saat-analizi": lambda: print(saat_analizi()),
        "on-yukle": lambda: print(on_yukle(a.arg)),
        "tick": tick,
        "cloud": cloud_run,
        "selftest": selftest,
        "muzik-ekle": lambda: __import__("tools.muzik_ekle", fromlist=["main"]).main(),
        "produce-due": lambda: produce_due([a.arg] + a.more if a.arg else [date.isoformat()]),
        "uret-elle": lambda: uret_elle(a.arg),
        "yeniden-kur": lambda: yeniden_kur(a.arg),
        "resim-yenile": lambda: resim_yenile(a.arg),
        "bank": lambda: print(voice_bank(int(a.arg) if a.arg else BANK_PER_DAY)),
        "health": lambda: print(health_report(send=False)),
        "resim-dene": lambda: resim_dene(a.arg),
        "blender-dene": lambda: blender_dene(a.arg),
        "kodtest": kod_test,
        "youtube": lambda: youtube_sync(),
    }
    if a.cmd not in cmds:
        ap.error("bilinmeyen komut")
    try:
        cmds[a.cmd]()
    except KeyboardInterrupt:
        raise
    except Exception as e:
        log(f"{a.cmd} FAILED: {e}\n{traceback.format_exc()[-2000:]}")
        notify(f"🚨 <b>Hata</b> ({a.cmd}): {redact(str(e))[:400]}\n/log ile ayrıntı görebilirsin.")
        sys.exit(1)


if __name__ == "__main__":
    main()
