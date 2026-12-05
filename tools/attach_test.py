"""Create UNPUBLISHED Reels containers with audio_configuration to test which audio_ids are accepted.
Never calls media_publish. Containers expire on their own after 24h. Prints no secrets."""
import json, os, sys, time, urllib.parse, urllib.request

env = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/.config/huzur-notlar/meta.env")) if "=" in l)
TOK, IG = env["META_PAGE_TOKEN"], env["IG_USER_ID"]
VIDEO = sys.argv[1]
TESTS = [a.split(":") for a in sys.argv[2:]]  # label:audio_id


def call(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "body": e.read().decode()[:400].replace(TOK, "***")}


size = os.path.getsize(VIDEO)
for label, aid in TESTS:
    params = {
        "media_type": "REELS", "upload_type": "resumable", "caption": "test (yayinlanmayacak)",
        "share_to_feed": "false",
        "audio_configuration": json.dumps({"audio_id": aid, "audio_volume": 25, "video_volume": 100}),
        "access_token": TOK,
    }
    c = call(f"https://graph.facebook.com/v23.0/{IG}/media", data=urllib.parse.urlencode(params).encode(), method="POST")
    if "id" not in c:
        print(label, aid, "CREATE FAILED:", json.dumps(c)[:400]); continue
    cid = c["id"]
    up = call(f"https://rupload.facebook.com/ig-api-upload/v23.0/{cid}", data=open(VIDEO, "rb").read(),
              headers={"Authorization": f"OAuth {TOK}", "offset": "0", "file_size": str(size)}, method="POST")
    status = {}
    for _ in range(12):
        time.sleep(5)
        status = call(f"https://graph.facebook.com/v23.0/{cid}?fields=status_code,status&access_token={TOK}")
        if status.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
            break
    print(label, aid, "upload:", json.dumps(up)[:120], "->", status.get("status_code"), status.get("status", ""))
