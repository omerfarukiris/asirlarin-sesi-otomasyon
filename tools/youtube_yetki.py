"""One-time YouTube permission for the channel owner (no extra packages).

  python tools/youtube_yetki.py      # opens the Google consent page; the owner picks the Asırların Sesi channel

Writes ~/.config/huzur-notlar/youtube_token.json (refresh token, chmod 600) and prints only the channel name.
Never print the token or the client secret.
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import requests

CONF = Path.home() / ".config" / "huzur-notlar"
CLIENT = CONF / "youtube_client.json"
TOKEN = CONF / "youtube_token.json"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def main():
    c = json.loads(CLIENT.read_text())["installed"]
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if q.get("state") == state and ("code" in q or "error" in q):
                got.update(q)
                body = "Tamam, bu pencereyi kapatabilirsiniz." if "code" in q else f"Hata: {q.get('error')}"
            else:
                body = "Beklenmeyen istek."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print("İzin sayfası:", url, flush=True)
    webbrowser.open(url)
    t = threading.Thread(target=lambda: [srv.handle_request() for _ in range(20) if not got])
    t.start()
    t.join(timeout=900)
    srv.server_close()
    if "code" not in got:
        sys.exit(f"izin alınamadı: {got.get('error', 'zaman aşımı')}")
    r = requests.post(c["token_uri"], data={
        "code": got["code"], "client_id": c["client_id"], "client_secret": c["client_secret"],
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}, timeout=30)
    r.raise_for_status()
    tok = r.json()
    if "refresh_token" not in tok:
        sys.exit("yenileme anahtarı gelmedi")
    TOKEN.write_text(json.dumps({"refresh_token": tok["refresh_token"], "scope": tok.get("scope", "")}))
    os.chmod(TOKEN, 0o600)
    ch = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                      headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=30).json()
    names = [(i["id"], i["snippet"]["title"]) for i in ch.get("items", [])]
    print("bağlanan kanal:", names or "YOK")


if __name__ == "__main__":
    main()
