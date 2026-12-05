"""Search the Instagram Audio API catalog for candidate tracks. Prints no secrets."""
import json, os, sys, urllib.parse, urllib.request

env = {}
for line in open(os.path.expanduser("~/.config/huzur-notlar/meta.env")):
    if "=" in line:
        k, v = line.strip().split("=", 1)
        env[k] = v
TOK, IG = env["META_PAGE_TOKEN"], env["IG_USER_ID"]


def search(q, kind="music"):
    params = {"ig_user_id": IG, "audio_type": kind, "search_query": q, "access_token": TOK}
    url = "https://graph.facebook.com/v23.0/ig_audio?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.load(r)
    except Exception as e:  # noqa: BLE001
        return [{"error": str(e).replace(TOK, "***")}]
    return data.get("audio", [])


queries = sys.argv[1:]
out = {}
for q in queries:
    rows = search(q, os.environ.get("KIND","music"))
    out[q] = [
        {
            "id": a.get("audio_id"),
            "title": a.get("title"),
            "artist": a.get("artist_name") or a.get("display_artist") or a.get("ig_username"),
            "sec": round((a.get("duration_in_ms") or 0) / 1000),
            "explicit": a.get("is_explicit"),
        }
        for a in rows[:8]
    ] if rows and "error" not in rows[0] else rows
print(json.dumps(out, ensure_ascii=False, indent=1))
