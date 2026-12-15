"""Keep data/ in step between the cloud runner and the Mac (both change it).

  python tools/veri_esitle.py pull   # bring the other side's changes into data/ (merge, no commit)
  python tools/veri_esitle.py push   # merge, commit data/ + runs/ and push (retries on races)
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.veri_birlestir import merge  # noqa: E402

FILES = {"queue.json": "data/queue.json", "tg_offset.json": "data/tg_offset.json", "state.json": "data/state.json",
         "series.json": "data/series.json", "bank.json": "data/bank.json", "spend.json": "data/spend.json",
         "plan.json": "data/plan.json", "uretim.json": "data/uretim.json", "youtube.json": "data/youtube.json", "hikaye.json": "data/hikaye.json", "facebook.json": "data/facebook.json", "yorumlar.json": "data/yorumlar.json", "embed.json": "data/music/embed.json"}
GIT_ID = ["-c", "user.name=otomasyon", "-c", "user.email=otomasyon@users.noreply.github.com"]


def git(*a, check=False):
    # identity on every call: a rebase also writes commits, and on a runner without user.name it failed with
    # "Committer identity unknown" -> the queue was never saved and the next run re-made the videos (8 Dec 2026)
    return subprocess.run(["git", *GIT_ID, *a], cwd=ROOT, capture_output=True, text=True, check=check)


def pull():
    git("fetch", "-q")
    with tempfile.TemporaryDirectory() as t:
        ours, theirs = Path(t, "ours"), Path(t, "theirs")
        ours.mkdir()
        theirs.mkdir()
        for name, rel in FILES.items():
            if (ROOT / rel).exists():
                shutil.copy(ROOT / rel, ours / name)
            r = git("show", f"origin/main:{rel}")
            if r.returncode == 0:
                (theirs / name).write_text(r.stdout)
        import json
        for name, obj in merge(ours, theirs).items():
            (ROOT / FILES[name]).write_text(json.dumps(obj, ensure_ascii=False, indent=1))


def push(msg="durum"):
    for _ in range(4):
        pull()
        git("add", "-A", "data", "runs")
        if git("diff", "--cached", "--quiet").returncode != 0:
            git("commit", "-q", "-m", msg)
        # rebase our commits onto the other side's; -X theirs = on a data conflict our side wins.
        # Never `reset --soft` here: that commits the whole index, and a runner with an old checkout
        # silently reverted newer code that way (7 Dec 2026).
        r = git("pull", "-q", "--rebase", "--autostash", "-X", "theirs")
        if r.returncode != 0:
            print("rebase olmadı:", (r.stderr or r.stdout)[-600:], flush=True)
            print(git("status", "-s").stdout[-1500:], flush=True)
            git("rebase", "--abort")
            import time
            time.sleep(5)
            continue
        p = git("push", "-q")
        if p.returncode == 0:
            return True
        print("push olmadı:", p.stderr[-400:], flush=True)
    return False


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "push"
    if cmd == "pull":
        pull()
    else:
        import datetime as dt
        ok = push(f"durum {dt.datetime.now():%Y-%m-%d %H:%M}")
        print("gönderildi" if ok else "GÖNDERİLEMEDİ")
        sys.exit(0 if ok else 1)
