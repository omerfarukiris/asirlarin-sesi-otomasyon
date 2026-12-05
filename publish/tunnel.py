"""Expose ONE local file at a temporary public HTTPS address (localhost.run SSH tunnel, no install).

Used only as a fallback when Instagram's direct upload (rupload) fails: Instagram then downloads the
video from this address. Serves a private temp folder holding just that file under a random name;
the tunnel and the server are closed as soon as Instagram has fetched it.
"""
import http.server
import os
import re
import secrets
import shutil
import socketserver
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def public_url(path: Path, timeout=60):
    tmp = Path(tempfile.mkdtemp(prefix="ig_share_"))
    name = f"{secrets.token_hex(16)}.mp4"
    os.link(path, tmp / name) if os.stat(path).st_dev == os.stat(tmp).st_dev else shutil.copy(path, tmp / name)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(tmp), **k)

        def list_directory(self, path):  # never list the folder
            self.send_error(404)

        def log_message(self, *a):
            pass

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ssh = subprocess.Popen(["ssh", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=20",
                            "-o", "ExitOnForwardFailure=yes", "-o", "BatchMode=yes", "-R", f"80:127.0.0.1:{port}",
                            "nokey@localhost.run", "--", "--output", "json"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        base, t0 = None, time.time()
        while time.time() - t0 < timeout and ssh.poll() is None:
            line = ssh.stdout.readline()
            m = re.search(r'"address":"([a-z0-9.-]+\.lhr\.life)"', line or "")
            if m:
                base = "https://" + m.group(1)
                break
        if not base:
            raise RuntimeError("geçici adres açılamadı (localhost.run)")
        threading.Thread(target=lambda: [None for _ in ssh.stdout], daemon=True).start()  # drain output
        yield f"{base}/{name}"
    finally:
        ssh.terminate()
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
