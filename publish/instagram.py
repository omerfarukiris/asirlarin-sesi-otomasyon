"""Instagram Graph API: upload Reel (resumable) with library music attached, then publish. Never prints secrets.
Every post carries Meta's AI label (is_ai_generated, 27 Dec 2026): since 2 Dec 2026 realistic AI content without
it (our narrator's voice) is not recommended to non-followers. It can only be set when the container is made."""
import json
import os
import subprocess
from pathlib import Path
import time

import requests

from config import redact, secrets

GV = "v23.0"


def _env():
    s = secrets()
    return s["META_PAGE_TOKEN"], s["IG_USER_ID"]


def _check(r):
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError(f"HTTP {r.status_code}")
    if r.status_code >= 400 or "error" in j:
        raise RuntimeError(redact(json.dumps(j)[:500]))
    return j


def _ig_copy(video_path, tier=0):
    """Meta's upload server (rupload) must finish processing within ~30 s, or it drops the file
    ('ProcessingFailedError', 0 bytes received, container stuck IN_PROGRESS forever). Tested 6 Dec 2026:
    1080p failed even at 10 MB; 720p ~1.2 Mbps (9.6 MB for 88 s) passed in 22 s. So upload a 720p copy;
    tier 1 is a lighter fallback."""
    src = Path(video_path)
    if tier == "hd":
        return hd_kopya(src, IG_HD_MB)
    if tier == 0 and src.name.endswith(("_ig0.mp4", "__yayin.mp4")) and src.stat().st_size <= 6_300_000:
        return str(src)  # already a small upload copy (cloud: downloaded from storage)
    # Meta's upload server drops files it cannot process in ~30 s: keep the copy near 10 MB however long the
    # video is (82 s at 1200k = 13 MB failed on 7 Dec 2026; the 800k retry passed)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(src)], capture_output=True, text=True).stdout.strip() or 60)
    target_mb = [6, 4.5, 3.5][tier]   # 7 Dec 2026 evening: only uploads under ~30 s passed (slow uplink)
    kbps = min([1200, 800, 600][tier], int(target_mb * 1000 * 8 / max(dur, 1)) - 100)
    # 8 Dec 2026: at 99 s the 128k audio alone was ~1.6 MB, so every tier came out ~6 MB and all failed.
    # Lighter tiers now cut the audio too and allow a lower video floor.
    abr = ["128k", "96k", "64k"][tier]
    rate = f"{max(kbps, [350, 300, 220][tier])}k"
    out = src.with_name(f"{src.stem}_up{tier}.mp4" if src.name.endswith(("_ig0.mp4", "__yayin.mp4")) else f"{src.stem}_ig{tier}.mp4")
    def _dur(p):
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     str(p)], capture_output=True, text=True).stdout.strip() or 0)
    # a copy is reused only if it is complete (7 Dec 2026: an encode stopped halfway left a 14 s file that went out)
    if out.exists() and (out.stat().st_mtime < src.stat().st_mtime or abs(_dur(out) - dur) > 1.0):
        out.unlink()
    if not out.exists():
        tmp = out.with_name(out.stem + ".part.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", "scale=720:1280",
                        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30", "-preset", "slow",
                        "-crf", "24", "-maxrate", rate, "-bufsize", str(int(rate[:-1]) * 2) + "k",
                        "-c:a", "aac", "-b:a", abr, "-ar", "48000", "-ac", "2", "-movflags", "+faststart",
                        str(tmp)], check=True)
        if abs(_dur(tmp) - dur) > 1.0:
            raise RuntimeError(f"yükleme kopyası eksik: {_dur(tmp):.1f}/{dur:.1f} sn")
        tmp.replace(out)
    return str(out)


HD_MB = 22          # stored 1080p copy (YouTube and Facebook take it as it is)
IG_HD_MB = 12       # size limit of a 1080p Instagram copy
IG_HD = False       # 27 Dec 2026: 1080p was refused at 28, 20 and 14 MB (even from the cloud's fast line), and in the
                    # evening even 6 MB 720p files often are: Instagram keeps 720p. True = the test uploads try again
SON_KADEME = None   # which copy the last start_container sent: "hd" or 0-2


def genislik(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width",
                        "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    return int(r.stdout.strip().strip(",") or 0)


def hd_kopya(video_path, mb=None):
    """1080p copy for storage, YouTube and Facebook, and for Instagram when its test upload passed (27 Dec 2026:
    Instagram shows low-resolution Reels to fewer people). A smaller picture is returned as it is."""
    src = Path(video_path)
    hedef = mb or HD_MB
    if genislik(src) < 1080 or (src.stat().st_size <= hedef * 1e6 and src.name.endswith(("_ig0.mp4", "__yayin.mp4"))):
        return str(src)
    out = src.with_name(f"{src.stem}_hd{hedef}.mp4")
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        return str(out)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(src)], capture_output=True, text=True).stdout.strip())
    kbps = min(3500, int(hedef * 0.93 * 8000 / dur) - 160)
    tmp = out.with_name(out.stem + ".part.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", "scale=1080:1920", "-c:v", "libx264",
                    "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30", "-preset", "slow", "-crf", "21",
                    "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                    "-ac", "2", "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(out)
    return str(out)


def status(cid):
    tok, _ = _env()
    st = _check(requests.get(f"https://graph.facebook.com/{GV}/{cid}",
                             params={"fields": "status_code,status,video_status", "access_token": tok}, timeout=30))
    if (st.get("video_status") or {}).get("uploading_phase", {}).get("status") == "error":
        return "ERROR", "upload never arrived"  # stays IN_PROGRESS forever otherwise
    return st.get("status_code"), st.get("status", "")


def start_container(video_path, caption, audio_id=None, audio_volume=25, thumb_offset=None, hd=False):
    """Create the Reel container and upload a 720p copy in one request. Verifies that Meta really
    received the bytes (video_status); if not, retries once with a lighter copy in a new container.
    hd=True tries the 1080p copy first."""
    global SON_KADEME
    tok, ig = _env()
    params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
              "share_to_feed": "true", "is_ai_generated": "true", "access_token": tok}
    if audio_id:
        params["audio_configuration"] = json.dumps({"audio_id": str(audio_id), "audio_volume": audio_volume,
                                                    "video_volume": 100})
    if thumb_offset is not None:  # the cover is stamped on the opening frames (media/cover.py)
        params["thumb_offset"] = str(int(thumb_offset))
    last = None
    if hd and genislik(video_path) < 1080:
        hd = False
    for tier in (("hd",) if hd else ()) + (0, 1, 2):
        path = _ig_copy(video_path, tier)
        size = os.path.getsize(path)
        c = _check(requests.post(f"https://graph.facebook.com/{GV}/{ig}/media", data=params, timeout=60))
        uri = c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GV}/{c['id']}"
        SON_KADEME = tier
        _ilog(f"container {c['id']}: uploading {size // 1_000_000} MB ({'1080p' if tier == 'hd' else f'720p tier {tier}'})")
        with open(path, "rb") as f:
            r = requests.post(uri, data=f.read(), timeout=300, headers={
                "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
        time.sleep(5)
        vs = requests.get(f"https://graph.facebook.com/{GV}/{c['id']}", params={
            "fields": "video_status", "access_token": tok}, timeout=30).json().get("video_status", {})
        up = vs.get("uploading_phase", {})
        if r.status_code == 200 or up.get("status") == "complete":
            _ilog("upload complete, Instagram is processing")
            return c["id"]
        last = f"upload {r.status_code}: {r.text[:120]} / {up.get('errors')}"
        _ilog(f"upload not received ({last}); trying a lighter copy")
    raise RuntimeError(last or "upload failed")


def start_story(video_path):
    """Upload a story video (3-60 s, 9:16) the same way as a Reel; returns the container id (10 Dec 2026)."""
    tok, ig = _env()
    params = {"media_type": "STORIES", "upload_type": "resumable", "is_ai_generated": "true", "access_token": tok}
    last = None
    for tier in (0, 1, 2):
        path = _ig_copy(video_path, tier)
        size = os.path.getsize(path)
        c = _check(requests.post(f"https://graph.facebook.com/{GV}/{ig}/media", data=params, timeout=60))
        uri = c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GV}/{c['id']}"
        _ilog(f"story {c['id']}: uploading {size // 1_000_000} MB (tier {tier})")
        with open(path, "rb") as fh:
            r = requests.post(uri, data=fh.read(), timeout=300, headers={
                "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
        time.sleep(5)
        vs = requests.get(f"https://graph.facebook.com/{GV}/{c['id']}", params={
            "fields": "video_status", "access_token": tok}, timeout=30).json().get("video_status", {})
        if r.status_code == 200 or vs.get("uploading_phase", {}).get("status") == "complete":
            return c["id"]
        last = f"upload {r.status_code}: {r.text[:120]}"
        _ilog(f"story upload not received ({last})")
    raise RuntimeError(last or "story upload failed")


def create_container(video_path, caption, audio_id=None, audio_volume=25, cover_offset_ms=None):
    tok, ig = _env()
    video_path = _ig_copy(video_path)
    params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
              "share_to_feed": "true", "is_ai_generated": "true", "access_token": tok}
    if audio_id:
        params["audio_configuration"] = json.dumps({"audio_id": str(audio_id), "audio_volume": audio_volume,
                                                    "video_volume": 100})
    if cover_offset_ms is not None:
        params["thumb_offset"] = str(int(cover_offset_ms))
    c = _check(requests.post(f"https://graph.facebook.com/{GV}/{ig}/media", data=params, timeout=60))
    cid, uri = c["id"], c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GV}/{c['id']}"
    _ilog(f"container {cid}: uploading {os.path.getsize(video_path)//1_000_000} MB")
    _upload_chunks(uri, video_path, tok)
    _ilog("upload sent, waiting for Instagram processing")
    try:
        return _wait(cid, tok)
    except RuntimeError as e:
        _ilog(f"direct upload not accepted ({e}); trying temporary-address fallback")
        return _create_from_url(video_path, params, tok)


def _ilog(msg):
    with open(Path(__file__).resolve().parent.parent / "runs" / "huzur.log", "a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} ig: {msg}\n")  # direct upload really failed: let Instagram fetch it


def _upload_chunks(uri, video_path, tok):
    """Whole file in ONE request (parts make the container fail). Instagram usually answers with a
    misleading 400 'ProcessingFailedError' even when the video is fine, so the container status decides."""
    size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        data = f.read()
    for attempt in range(3):
        try:
            requests.post(uri, data=data, timeout=900, headers={
                "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
            return
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(10)


def _create_from_url(video_path, params, tok):
    from publish.tunnel import public_url
    _, ig = _env()
    p = {k: v for k, v in params.items() if k != "upload_type"}
    with public_url(Path(video_path)) as url:
        p["video_url"] = url
        cid = _check(requests.post(f"https://graph.facebook.com/{GV}/{ig}/media", data=p, timeout=60))["id"]
        return _wait(cid, tok)


def _wait(cid, tok):
    for _ in range(40):  # every 30 s, max 20 min (status polls count toward Meta's hourly app limit)
        time.sleep(30)
        st = _check(requests.get(f"https://graph.facebook.com/{GV}/{cid}",
                                 params={"fields": "status_code,status", "access_token": tok}, timeout=30))
        if _ % 2 == 0:
            _ilog(f"status {st.get('status_code')}")
        if st.get("status_code") == "FINISHED":
            return cid
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {st.get('status_code')}: {st.get('status', '')}")
    raise RuntimeError("container processing timeout")


def publish(container_id):
    tok, ig = _env()
    mid = _check(requests.post(f"https://graph.facebook.com/{GV}/{ig}/media_publish",
                               data={"creation_id": container_id, "access_token": tok}, timeout=60))["id"]
    info = _check(requests.get(f"https://graph.facebook.com/{GV}/{mid}",
                               params={"fields": "permalink,timestamp", "access_token": tok}, timeout=30))
    return {"media_id": mid, "permalink": info.get("permalink"), "timestamp": info.get("timestamp")}


def download(media_id, out):
    """Save a published Reel (our own) to `out` from its media_url."""
    tok, _ = _env()
    m = _check(requests.get(f"https://graph.facebook.com/{GV}/{media_id}",
                            params={"fields": "media_url", "access_token": tok}, timeout=30))
    tmp = Path(out).with_suffix(".part")
    with requests.get(m["media_url"], stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(out)
    return str(out)


def copyright_check(media_id):
    """Instagram's own copyright scan of a published video: (status, matches) or (None, []) if not ready."""
    tok, _ = _env()
    j = requests.get(f"https://graph.facebook.com/{GV}/{media_id}", timeout=30, params={
        "fields": "copyright_check_information", "access_token": tok}).json()
    info = j.get("copyright_check_information") or {}
    st = info.get("status") or {}
    return st.get("status"), (info.get("copyright_matches") or []) if st.get("matches_found") else []


def quota():
    tok, ig = _env()
    j = _check(requests.get(f"https://graph.facebook.com/{GV}/{ig}/content_publishing_limit",
                            params={"fields": "quota_usage,config", "access_token": tok}, timeout=30))
    return j.get("data", [{}])[0]


def insights(media_id):
    tok, _ = _env()
    metrics = "views,reach,likes,comments,shares,saved,total_interactions,ig_reels_avg_watch_time,ig_reels_video_view_total_time"
    r = requests.get(f"https://graph.facebook.com/{GV}/{media_id}/insights",
                     params={"metric": metrics, "access_token": tok}, timeout=30)
    j = _check(r)
    return {m["name"]: (m.get("values") or [{}])[0].get("value") for m in j.get("data", [])}


def recent_media(limit=30):
    tok, ig = _env()
    j = _check(requests.get(f"https://graph.facebook.com/{GV}/{ig}/media",
                            params={"fields": "id,caption,permalink,timestamp,media_product_type",
                                    "limit": limit, "access_token": tok}, timeout=30))
    return j.get("data", [])


def comments(media_id, limit=50):
    """Top-level comments of our Reel with our own replies (needs instagram_manage_comments)."""
    tok, _ = _env()
    j = _check(requests.get(f"https://graph.facebook.com/{GV}/{media_id}/comments", timeout=30, params={
        "fields": "id,text,username,timestamp,replies{username}", "limit": limit, "access_token": tok}))
    return j.get("data", [])


def reply(comment_id, text):
    """Answer a comment under our Reel (needs instagram_manage_comments)."""
    tok, _ = _env()
    return _check(requests.post(f"https://graph.facebook.com/{GV}/{comment_id}/replies", timeout=30,
                                data={"message": text, "access_token": tok}))["id"]
