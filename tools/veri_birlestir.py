"""Merge two copies of the data/ state (the cloud and the Mac both update it).

Usage: python tools/veri_birlestir.py OURS_DIR THEIRS_DIR OUT_DIR
Each dir holds copies of data/*.json (and data/music/embed.json). Rules:
- queue: per video id, keep the copy that got further (produced < sent < approved < published);
  on a tie keep OURS. Videos only one side knows are kept.
- tg_offset: the larger offset (never re-handle a Telegram button).
- state / series / bank: union, OURS wins on the same key.
- uretim: per video, the newer record wins; attempts = the larger count.
- youtube: per video, a record with a YouTube video id always wins (never upload twice); else the newer.
- spend: per month and kind, the larger number.
- plan: the newest plan (made_at), then the one that reaches further.
- music library: union by track; a track blocked (approved: false) on either side stays blocked.
"""
import json
import sys
from pathlib import Path

RANK = {"produced": 1, "redo": 2, "sent": 2, "approved": 3, "failed": 4, "rejected": 4,
        "obsolete_old_style": 4, "held": 2, "published": 5}


def load(d, name, default):
    try:
        return json.loads((Path(d) / name).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def merge(ours, theirs):
    out = {}
    q1, q2 = load(ours, "queue.json", []), load(theirs, "queue.json", [])
    by = {i["id"]: i for i in q2}
    def pick(a, b):
        """a = ours, b = theirs. A deliberate reset ("reset_at", e.g. a post deleted and re-queued) beats a
        state that is older than the reset; otherwise the copy that got further wins (tie: ours)."""
        ra, rb = a.get("reset_at", ""), b.get("reset_at", "")
        if ra > rb and ra > (b.get("published_at") or ""):
            return a
        if rb > ra and rb > (a.get("published_at") or ""):
            return b
        return a if RANK.get(a.get("state"), 0) >= RANK.get(b.get("state"), 0) else b
    for i in q1:
        o = by.get(i["id"])
        by[i["id"]] = i if o is None else pick(i, o)
    order = [i["id"] for i in q2] + [i["id"] for i in q1 if i["id"] not in {x["id"] for x in q2}]
    out["queue.json"] = [by[k] for k in order]

    out["tg_offset.json"] = {"offset": max(load(ours, "tg_offset.json", {"offset": 0}).get("offset", 0),
                                           load(theirs, "tg_offset.json", {"offset": 0}).get("offset", 0))}
    for name in ("state.json", "series.json", "bank.json"):
        m = dict(load(theirs, name, {}))
        m.update(load(ours, name, {}))
        if name == "series.json":   # a record changed on purpose ("reset_at") beats an older copy (24 Dec 2026)
            for k, v in load(theirs, name, {}).items():
                if v.get("reset_at", "") > m[k].get("reset_at", ""):
                    m[k] = v
        out[name] = m

    # production attempts/lock per video: the newer record wins, the attempt count never goes down
    u1, u2 = load(ours, "uretim.json", {}), load(theirs, "uretim.json", {})
    ur = {}
    for k in set(u1) | set(u2):
        a, b = u1.get(k, {}), u2.get(k, {})
        r = dict(a if a.get("guncel", "") >= b.get("guncel", "") else b)
        r["deneme"] = max(a.get("deneme", 0), b.get("deneme", 0))
        ur[k] = r
    out["uretim.json"] = ur

    # YouTube uploads per queue id: once a side has the video id, that record wins (no second upload)
    y1, y2 = load(ours, "youtube.json", {}), load(theirs, "youtube.json", {})
    yt = {}
    for k in set(y1) | set(y2):
        a, b = y1.get(k, {}), y2.get(k, {})
        if bool(a.get("video_id")) != bool(b.get("video_id")):
            yt[k] = a if a.get("video_id") else b
        else:
            r = dict(a if a.get("guncel", "") >= b.get("guncel", "") else b)
            r["deneme"] = max(a.get("deneme", 0), b.get("deneme", 0))
            yt[k] = r
    out["youtube.json"] = yt

    # Instagram stories per queue id: the record with a media id wins (never post twice)
    h1, h2 = load(ours, "hikaye.json", {}), load(theirs, "hikaye.json", {})
    hk = {}
    for k in set(h1) | set(h2):
        a, c = h1.get(k, {}), h2.get(k, {})
        if bool(a.get("media_id")) != bool(c.get("media_id")):
            hk[k] = a if a.get("media_id") else c
        else:
            r = dict(a if a.get("guncel", "") >= c.get("guncel", "") else c)
            r["deneme"] = max(a.get("deneme", 0), c.get("deneme", 0))
            hk[k] = r
    out["hikaye.json"] = hk

    # Facebook Reels per queue id (same rule as stories: the record with a video id wins, never post twice);
    # comment answers per comment id: an answered record (reply id) wins, so a comment is never answered twice
    for name, done in (("facebook.json", "video_id"), ("yorumlar.json", "cevap_id")):
        f1, f2 = load(ours, name, {}), load(theirs, name, {})
        fb = {}
        for k in set(f1) | set(f2):
            a, c = f1.get(k, {}), f2.get(k, {})
            if bool(a.get(done)) != bool(c.get(done)):
                fb[k] = a if a.get(done) else c
            else:
                r = dict(a if a.get("guncel", "") >= c.get("guncel", "") else c)
                r["deneme"] = max(a.get("deneme", 0), c.get("deneme", 0))
                fb[k] = r
        out[name] = fb

    s1, s2 = load(ours, "spend.json", {}), load(theirs, "spend.json", {})
    spend = {}
    for month in set(s1) | set(s2):
        a, b = s1.get(month, {}), s2.get(month, {})
        spend[month] = {k: max(a.get(k, 0), b.get(k, 0)) for k in set(a) | set(b)}
    out["spend.json"] = spend

    p1, p2 = load(ours, "plan.json", {"slots": []}), load(theirs, "plan.json", {"slots": []})
    last = lambda p: (p.get("made_at", ""), max((s["date"] for s in p.get("slots", [])), default=""))  # noqa: E731
    out["plan.json"] = p1 if last(p1) >= last(p2) else p2   # the newest plan wins (a re-plan may be shorter)

    e1, e2 = load(ours, "embed.json", []), load(theirs, "embed.json", [])
    lib = {m["audio_id"]: m for m in e2}
    for m in e1:
        o = lib.get(m["audio_id"])
        # a track blocked on the other side stays blocked, unless this side re-approved it later on purpose
        # ("onay_at", 8 Dec 2026: the owner picked catalog tracks that were switched off on 6 Dec)
        reok = m.get("approved") is True and m.get("onay_at", "") > ((o or {}).get("blocked") or {}).get("at", "")
        lib[m["audio_id"]] = dict(m, approved=False, blocked=o.get("blocked")) \
            if o is not None and o.get("approved") is False and not reok else m
    out["embed.json"] = list(lib.values())
    return out


if __name__ == "__main__":
    ours, theirs, dest = sys.argv[1:4]
    Path(dest).mkdir(parents=True, exist_ok=True)
    for name, obj in merge(ours, theirs).items():
        (Path(dest) / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    print("birleştirildi")
