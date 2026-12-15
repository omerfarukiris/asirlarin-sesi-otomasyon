"""YouTube Shorts upload for the channel owner's own channel (YouTube Data API v3, resumable upload).

Complete, working upload script (no extra packages: requests only). Never prints secrets.

  python -m publish.youtube kanal                      # which channel the saved permission belongs to
  python -m publish.youtube yukle VIDEO.mp4 "Başlık" "Açıklama" [private|unlisted|public]

Keys: ~/.config/huzur-notlar/youtube_client.json (OAuth desktop client) and youtube_token.json (refresh token,
written once by tools/youtube_yetki.py); in the cloud the same two values come from the environment
(YOUTUBE_CLIENT_JSON, YOUTUBE_REFRESH_TOKEN).

NOTE (8 Dec 2026): until the YouTube API compliance audit is approved, every video uploaded through an
unaudited project is locked as private forever. The automation must NOT call upload() before approval.
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

CONF = Path.home() / ".config" / "huzur-notlar"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
CHUNK = 8 * 1024 * 1024


def _client():
    raw = os.environ.get("YOUTUBE_CLIENT_JSON") or (CONF / "youtube_client.json").read_text()
    return json.loads(raw)["installed"]


def _refresh_token():
    return os.environ.get("YOUTUBE_REFRESH_TOKEN") or json.loads((CONF / "youtube_token.json").read_text())["refresh_token"]


def access_token():
    c = _client()
    r = requests.post(c["token_uri"], data={"client_id": c["client_id"], "client_secret": c["client_secret"],
                                             "refresh_token": _refresh_token(), "grant_type": "refresh_token"},
                      timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"YouTube izni yenilenemedi: HTTP {r.status_code} {r.json().get('error', '')}")
    return r.json()["access_token"]


def channel():
    """(id, title) of the channel the saved permission belongs to."""
    r = requests.get(f"{API}/channels", params={"part": "snippet", "mine": "true"},
                     headers={"Authorization": f"Bearer {access_token()}"}, timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    return (items[0]["id"], items[0]["snippet"]["title"]) if items else (None, None)


def upload(video_path, title, description, privacy="private", tags=None, made_for_kids=False):
    """Resumable upload of one Short. Returns the video id. Retries interrupted chunks."""
    video_path = Path(video_path)
    size = video_path.stat().st_size
    tok = access_token()
    meta = {"snippet": {"title": title[:100], "description": description[:5000], "tags": tags or [],
                        "categoryId": "27", "defaultLanguage": "tr", "defaultAudioLanguage": "tr"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids,
                       "containsSyntheticMedia": True}}
    r = requests.post(UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                      data=json.dumps(meta), timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"yükleme başlatılamadı: HTTP {r.status_code} {r.text[:300]}")
    session = r.headers["Location"]
    sent, tries = 0, 0
    with open(video_path, "rb") as f:
        while sent < size:
            f.seek(sent)
            chunk = f.read(CHUNK)
            end = sent + len(chunk) - 1
            try:
                r = requests.put(session, data=chunk, timeout=300,
                                 headers={"Content-Length": str(len(chunk)), "Content-Range": f"bytes {sent}-{end}/{size}"})
            except requests.RequestException:
                r = None
            if r is not None and r.status_code in (200, 201):
                return r.json()["id"]
            if r is not None and r.status_code == 308:  # chunk stored; continue after the last byte Google has
                rng = r.headers.get("Range")
                sent = int(rng.split("-")[1]) + 1 if rng else 0
                tries = 0
                continue
            tries += 1
            if tries > 5:
                raise RuntimeError(f"yükleme yarıda kaldı: {sent}/{size} bayt")
            time.sleep(5 * tries)
            q = requests.put(session, headers={"Content-Range": f"bytes */{size}"}, timeout=60)
            if q.status_code in (200, 201):
                return q.json()["id"]
            rng = q.headers.get("Range")
            sent = int(rng.split("-")[1]) + 1 if rng else 0
    raise RuntimeError("yükleme bitmedi")


def uploads():
    """Every video on our channel: [{id, title, privacy}] (the channel itself is the record of what is up)."""
    h = {"Authorization": f"Bearer {access_token()}"}
    ch = requests.get(f"{API}/channels", params={"part": "contentDetails", "mine": "true"}, headers=h, timeout=30)
    ch.raise_for_status()
    pl = ch.json()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    out, tok = [], None
    while True:
        r = requests.get(f"{API}/playlistItems", headers=h, timeout=30, params={
            "part": "snippet,status", "playlistId": pl, "maxResults": 50, "pageToken": tok})
        r.raise_for_status()
        j = r.json()
        out += [{"id": i["snippet"]["resourceId"]["videoId"], "title": i["snippet"]["title"],
                 "privacy": (i.get("status") or {}).get("privacyStatus")} for i in j.get("items", [])]
        tok = j.get("nextPageToken")
        if not tok:
            return out


def status(video_id):
    r = requests.get(f"{API}/videos", params={"part": "status,processingDetails", "id": video_id},
                     headers={"Authorization": f"Bearer {access_token()}"}, timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    return items[0] if items else None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "kanal"
    if cmd == "kanal":
        print("kanal:", channel())
    elif cmd == "yukle":
        vid = upload(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else "private")
        print("yüklendi:", f"https://youtube.com/shorts/{vid}")
