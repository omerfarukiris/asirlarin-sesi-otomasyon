"""Facebook Page Reels: the same video also goes to the "Asırların Sesi" page (15 Dec 2026, owner approved).
Needs pages_manage_posts on the page token. Never prints secrets."""
import os
import time
from pathlib import Path

import requests

from config import secrets
from publish.instagram import GV, _check, _ig_copy


def _env():
    s = secrets()
    return s["META_PAGE_TOKEN"], s["FB_PAGE_ID"]


def _yukle(video_path):
    """start → rupload; returns the video id. Nothing is public yet."""
    tok, page = _env()
    url = f"https://graph.facebook.com/{GV}/{page}/video_reels"
    vid = _check(requests.post(url, data={"upload_phase": "start", "access_token": tok}, timeout=60))["video_id"]
    size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        _check(requests.post(f"https://rupload.facebook.com/video-upload/{GV}/{vid}", data=f, timeout=600,
                             headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)}))
    return vid


def publish_reel(video_path, description):
    """Upload and publish; returns the video id once Facebook accepted it. A refused 1080p file (27 Dec 2026)
    is sent once more as the light 720p copy."""
    try:
        vid = _yukle(video_path)
    except RuntimeError as e:
        if izin_hatasi(e) or os.path.getsize(video_path) < 7_000_000:
            raise
        vid = _yukle(_ig_copy(video_path, 0))
    tok, page = _env()
    url = f"https://graph.facebook.com/{GV}/{page}/video_reels"
    _check(requests.post(url, timeout=60, data={"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                                 "description": description, "is_ai_generated": "true",
                                                 "access_token": tok}))
    return vid


def status(video_id):
    tok, _ = _env()
    j = _check(requests.get(f"https://graph.facebook.com/{GV}/{video_id}", timeout=30,
                            params={"fields": "status", "access_token": tok}))
    st = j.get("status") or {}
    return st.get("video_status"), st


def izin_hatasi(e) -> bool:
    """Missing permission / scope errors from the Graph API (then we wait for the owner to grant it)."""
    s = str(e)
    return any(k in s for k in ('"code": 10', '"code": 200', '"code": 3,', "permission", "Permission"))
