"""Renew the never-expiring Meta Page token with more permissions (15 Dec 2026: comment answers + Facebook Reels).

  python tools/meta_yetki.py     # opens the Facebook consent page; the owner presses "Continue"

Flow: code -> short user token -> long-lived user token -> Page token (never expires).
Writes META_PAGE_TOKEN into ~/.config/huzur-notlar/meta.env (chmod 600) and the GitHub secret, and prints
only the granted permission names. Never print a token or the app secret.
"""
import http.server
import os
import secrets
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import requests

GV = "v23.0"
ENV = Path.home() / ".config" / "huzur-notlar" / "meta.env"
PORT = 8765
REDIRECT = f"http://localhost:{PORT}/"
SCOPES = ["pages_show_list", "business_management", "instagram_basic", "instagram_manage_insights",
          "instagram_content_publish", "pages_read_engagement", "instagram_manage_comments", "pages_manage_posts"]
NEED = {"instagram_manage_comments", "pages_manage_posts", "instagram_content_publish"}


def read_env():
    env = {}
    for line in ENV.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def main():
    env = read_env()
    state = secrets.token_urlsafe(16)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if q.get("state") == state and ("code" in q or "error" in q):
                got.update(q)
                body = "Tamam, bu pencereyi kapatabilirsiniz." if "code" in q else f"Hata: {q.get('error_description', q.get('error'))}"
            else:
                body = "Beklenmeyen istek."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", PORT), H)
    url = f"https://www.facebook.com/{GV}/dialog/oauth?" + urllib.parse.urlencode({
        "client_id": env["META_APP_ID"], "redirect_uri": REDIRECT, "state": state, "response_type": "code",
        "scope": ",".join(SCOPES), "auth_type": "rerequest"})
    print("İzin sayfası:", url, flush=True)
    if "--acma" not in sys.argv:
        webbrowser.open(url)
    t = threading.Thread(target=lambda: [srv.handle_request() for _ in range(30) if not got])
    t.start()
    t.join(timeout=1200)
    srv.server_close()
    if "code" not in got:
        sys.exit(f"izin alınamadı: {got.get('error_description', got.get('error', 'zaman aşımı'))}")

    g = f"https://graph.facebook.com/{GV}"
    app = {"client_id": env["META_APP_ID"], "client_secret": env["META_APP_SECRET"]}
    short = requests.get(f"{g}/oauth/access_token", params=dict(app, redirect_uri=REDIRECT, code=got["code"]),
                         timeout=30).json().get("access_token")
    if not short:
        sys.exit("kullanıcı anahtarı alınamadı")
    long_ = requests.get(f"{g}/oauth/access_token", timeout=30, params=dict(
        app, grant_type="fb_exchange_token", fb_exchange_token=short)).json().get("access_token")
    if not long_:
        sys.exit("uzun süreli anahtar alınamadı")
    page = requests.get(f"{g}/{env['FB_PAGE_ID']}", params={"fields": "access_token,name", "access_token": long_},
                        timeout=30).json()
    ptok = page.get("access_token")
    if not ptok:
        sys.exit("sayfa anahtarı alınamadı (sayfa seçilmemiş olabilir)")
    dbg = requests.get(f"{g}/debug_token", timeout=30, params={
        "input_token": ptok, "access_token": f"{env['META_APP_ID']}|{env['META_APP_SECRET']}"}).json().get("data", {})
    scopes = set(dbg.get("scopes", []))
    print("sayfa:", page.get("name"), "| süresiz:", dbg.get("expires_at") == 0, "| izinler:", sorted(scopes))
    if not NEED <= scopes:
        sys.exit(f"eksik izin: {sorted(NEED - scopes)}; anahtar değiştirilmedi")

    lines = ENV.read_text().splitlines()
    lines = [f"META_PAGE_TOKEN={ptok}" if ln.startswith("META_PAGE_TOKEN=") else ln for ln in lines]
    ENV.write_text("\n".join(lines) + "\n")
    os.chmod(ENV, 0o600)
    print("meta.env güncellendi")
    r = subprocess.run(["gh", "secret", "set", "META_PAGE_TOKEN"], input=ptok, text=True, capture_output=True,
                       cwd=Path(__file__).resolve().parent.parent)
    print("GitHub secret:", "güncellendi" if r.returncode == 0 else f"OLMADI ({r.stderr.strip()[:200]})")


if __name__ == "__main__":
    main()
