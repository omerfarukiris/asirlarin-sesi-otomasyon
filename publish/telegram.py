"""Telegram approval bot (Bot API, long polling). Only the owner's chat id is accepted.

Queue item states: produced -> sent -> approved | rejected | redo | published | failed
"""
import json
import time
from pathlib import Path

import requests

from config import DATA, load_json, redact, save_json, secrets

QUEUE = DATA / "queue.json"
OFFSET = DATA / "tg_offset.json"


def _api(method, **kw):
    tok = secrets()["TELEGRAM_BOT_TOKEN"]
    files = kw.pop("files", None)
    # long polls wait ~50 s; a connection left hanging after the Mac sleeps must fail fast, not block 5 minutes
    wait = 300 if files else int(kw.get("timeout", 0) or 0) + 20
    r = requests.post(f"https://api.telegram.org/bot{tok}/{method}", data=kw, files=files, timeout=wait)
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError(f"telegram {method}: HTTP {r.status_code}")
    if not j.get("ok"):
        raise RuntimeError(redact(f"telegram {method}: {j.get('description')}"))
    return j["result"]


def owner_chat():
    return secrets()["TELEGRAM_CHAT_ID"]


def send_text(text, buttons=None):
    kw = {"chat_id": owner_chat(), "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"}
    if buttons:
        kw["reply_markup"] = json.dumps({"inline_keyboard": buttons})
    return _api("sendMessage", **kw)


def approval_buttons(item_id):
    return [[{"text": "✅ Onayla", "callback_data": f"ok:{item_id}"},
             {"text": "🎵 Müziği değiştir", "callback_data": f"music:{item_id}"}],
            [{"text": "🔁 Yeniden yap", "callback_data": f"redo:{item_id}"},
             {"text": "❌ İptal", "callback_data": f"no:{item_id}"}]]


def caption_for(item):
    return (f"<b>{item['slot_label']}</b> · {item['title']}\n"
            f"🎵 {item['music']['title'] if item.get('music') else 'müzik yok'}\n"
            + (f"⚠️ Otomatik kontrol: {', '.join(item['checks']['problems'])}\n" if item.get("checks", {}).get("problems") else "")
            + f"⏱ {item.get('checks', {}).get('duration', '?')} sn\n\n"
            f"{item['caption'][:650]}")


def _preview(path):
    """Telegram bots may upload max 50 MB: send a 720p preview, Instagram still gets the master file."""
    import subprocess
    src = Path(path)
    prev = src.with_name(src.stem + "_onizleme.mp4")
    if not prev.exists() or prev.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale=720:1280", "-c:v", "libx264",
                        "-crf", "26", "-preset", "fast", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                        str(prev)], check=True)
    return prev


def send_remixed(item, video):
    """New preview after a music change; the buttons move to this message."""
    with open(_preview(video), "rb") as f:
        msg = _api("sendVideo", chat_id=owner_chat(), caption=("🎵 Yeni müzikle: " + caption_for(item))[:1024],
                   parse_mode="HTML", supports_streaming="true",
                   reply_markup=json.dumps({"inline_keyboard": approval_buttons(item["id"])}), files={"video": f})
    try:  # old message loses its buttons
        _api("editMessageReplyMarkup", chat_id=owner_chat(), message_id=item["tg_message_id"],
             reply_markup=json.dumps({"inline_keyboard": []}))
    except Exception:  # noqa: BLE001
        pass
    item["tg_message_id"] = msg["message_id"]


def send_for_approval(item):
    with open(_preview(item["video"]), "rb") as f:
        msg = _api("sendVideo", chat_id=owner_chat(), caption=caption_for(item)[:1024], parse_mode="HTML",
                   supports_streaming="true", reply_markup=json.dumps({"inline_keyboard": approval_buttons(item["id"])}),
                   files={"video": f})
    item["tg_message_id"] = msg["message_id"]
    item["state"] = "sent"
    return item


def _update_caption(item, note):
    try:
        _api("editMessageCaption", chat_id=owner_chat(), message_id=item["tg_message_id"],
             caption=(caption_for(item) + f"\n\n<b>{note}</b>")[:1024], parse_mode="HTML",
             reply_markup=json.dumps({"inline_keyboard": [] if item["state"] in ("approved", "rejected") else approval_buttons(item["id"])}))
    except Exception:  # noqa: BLE001  network hiccup: the queue is already saved
        pass


def handle_callback(cb, on_music, on_redo):
    if str(cb["from"]["id"]) != str(owner_chat()):
        return
    action, item_id = cb["data"].split(":", 1)
    try:  # answer at once so the button stops spinning (Telegram drops answers after ~15 s)
        _api("answerCallbackQuery", callback_query_id=cb["id"],
             text={"ok": "✅ Onay alındı", "no": "İptal ediliyor", "music": "🎵 Müzik değişiyor (~1 dk)",
                   "redo": "🔁 Yeniden yapılıyor"}.get(action, "Alındı"))
    except Exception:  # noqa: BLE001  too old (cloud handled it later): the action still applies
        pass
    q = load_json(QUEUE, [])
    item = next((i for i in q if i["id"] == item_id), None)
    note = "Bulunamadı"
    if item and item["state"] == "approved" and item.get("oto_onay") and action == "no":
        # an automatically approved video can still be cancelled by the owner until it airs (15 Dec 2026)
        item["state"] = "rejected"
        save_json(QUEUE, q)
        _update_caption(item, "❌ İptal edildi (otomatik onay geri alındı)")
        return
    if item and item["state"] in ("sent", "produced"):
        if action == "ok":
            item["state"], note = "approved", f"✅ Onaylandı — {item['publish_at']} yayında"
        elif action == "no":
            item["state"], note = "rejected", "❌ İptal edildi"
        elif action == "music":
            item["music"] = on_music(item)
            note = f"🎵 Yeni müzik: {item['music']['title']}"
        elif action == "redo":
            item["state"], note = "redo", "🔁 Yeniden yapılıyor, hazır olunca tekrar gelecek"
        save_json(QUEUE, q)
        _update_caption(item, note)
        if action == "redo":
            on_redo(item)
    elif item:
        note = f"Durum: {item['state']}"
    log_note = note  # the answer was already sent at the start


def poll_once(on_music, on_redo, on_text=None):
    """Cloud mode: handle every update that arrived since the last run, then return."""
    off = load_json(OFFSET, {"offset": 0})["offset"]
    ups = _api("getUpdates", offset=off, timeout=0, allowed_updates=json.dumps(["callback_query", "message"]))
    for u in ups:
        off = u["update_id"] + 1
        save_json(OFFSET, {"offset": off})
        try:
            if "callback_query" in u:
                handle_callback(u["callback_query"], on_music, on_redo)
            elif "message" in u and on_text and str(u["message"]["chat"]["id"]) == str(owner_chat()):
                on_text(u["message"].get("text", ""))
        except Exception as e:
            print("handler error:", redact(str(e))[:300], flush=True)
    return len(ups)


def poll_forever(on_music, on_redo, on_text=None, before=None, after=None):
    off = load_json(OFFSET, {"offset": 0})["offset"]
    last_ok = time.time()
    while True:
        try:
            ups = _api("getUpdates", offset=off, timeout=50, allowed_updates=json.dumps(["callback_query", "message"]))
            last_ok = time.time()
        except Exception as e:  # network hiccups: back off and retry
            print("poll error:", redact(str(e))[:200], flush=True)
            if time.time() - last_ok > 180:  # stuck (seen after the Mac sleeps): exit, launchd starts a fresh bot
                print("telegram 3 dk ulaşılamadı, bot yeniden başlıyor", flush=True)
                raise SystemExit(1)
            time.sleep(5)
            continue
        if ups and before:
            try:
                before()
            except Exception as e:  # noqa: BLE001
                print("sync error:", redact(str(e))[:200], flush=True)
            off = max(off, load_json(OFFSET, {"offset": 0})["offset"])
            ups = [u for u in ups if u["update_id"] >= off]
        for u in ups:
            off = u["update_id"] + 1
            save_json(OFFSET, {"offset": off})
            try:
                if "callback_query" in u:
                    handle_callback(u["callback_query"], on_music, on_redo)
                elif "message" in u and on_text and str(u["message"]["chat"]["id"]) == str(owner_chat()):
                    on_text(u["message"].get("text", ""))
            except Exception as e:
                print("handler error:", redact(str(e))[:300], flush=True)
        if ups and after:
            try:
                after()
            except Exception as e:  # noqa: BLE001
                print("sync error:", redact(str(e))[:200], flush=True)


def send_music_sample(music, reply_to=None):
    """Send a 30 s sample of the chosen Instagram library track, so the owner can hear it before approving."""
    import subprocess
    import tempfile
    from publish.instagram import _env
    if not music:
        return
    try:
        tok, ig = _env()
        import re
        title = music["title"].split(" – ")[0]
        artist = music["title"].split(" – ")[1] if " – " in music["title"] else ""
        short = re.sub(r"\s*\(.*?\)", "", title).strip()
        hit = None
        for q in (f"{short} {artist}".strip(), short, title):
            r = requests.get("https://graph.facebook.com/v23.0/ig_audio", timeout=30, params={
                "ig_user_id": ig, "audio_type": "music", "search_query": q, "access_token": tok}).json()
            hit = next((a for a in r.get("audio", []) if a.get("audio_id") == str(music["audio_id"])), None)
            if hit:
                break
        if not hit or not hit.get("download_url"):  # not in the API catalog: give the Instagram link instead
            kw = {"chat_id": owner_chat(), "disable_web_page_preview": "false",
                  "text": f"🎵 {music['title']}\nDinlemek için: https://www.instagram.com/reels/audio/{music['audio_id']}/"}
            if reply_to:
                kw["reply_to_message_id"] = reply_to
            _api("sendMessage", **kw)
            return
        with tempfile.TemporaryDirectory() as d:
            src, out = f"{d}/src", f"{d}/ornek.mp3"
            open(src, "wb").write(requests.get(hit["download_url"], timeout=60).content)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "10", "-t", "30", "-i", src, "-b:a", "128k",
                            "-af", "afade=t=in:d=1,afade=t=out:st=28:d=2", out], check=True)
            kw = {"chat_id": owner_chat(), "title": music["title"][:60], "performer": "Müzik örneği"}
            if reply_to:
                kw["reply_to_message_id"] = reply_to
            with open(out, "rb") as f:
                _api("sendAudio", files={"audio": f}, **kw)
    except Exception as e:  # noqa: BLE001  a missing sample must never block approval
        with open(Path(__file__).resolve().parent.parent / "runs" / "huzur.log", "a") as f:
            f.write(f"music sample failed: {redact(str(e))[:200]}\n")
