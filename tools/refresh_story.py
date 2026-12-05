"""Re-edit existing scripts for story flow (narration only; visuals kept), then fact-check narration.
Usage: python tools/refresh_story.py runs/2026-12-06/slot1 [more run dirs in story order]"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import huzur  # noqa: E402
from agents.llm import run_role  # noqa: E402
from config import load_json, save_json  # noqa: E402

prev = ""
for d in sys.argv[1:]:
    run = Path(d)
    script = load_json(run / "script.json", None)
    plan = load_json(huzur.PLAN, {"slots": []})["slots"]
    date, slot = run.parent.name, run.name.replace("slot", "")
    sp = [s for s in plan if s["date"] == date and str(s["slot"]) == slot][0]
    new = huzur.edit_flow(json.loads(json.dumps(script)), sp, prev)
    chk = run_role("dogrulayici", json.dumps(new, ensure_ascii=False), tools=("WebSearch", "WebFetch"), timeout=1500)
    if chk.get("ok") and len(chk["script"].get("scenes", [])) == len(script["scenes"]):
        new = dict(new, summary=chk["script"].get("summary", new.get("summary")), caption=chk["script"].get("caption", new.get("caption")))
        for a, b in zip(new["scenes"], chk["script"]["scenes"]):
            a["narration"] = b["narration"]
    for a, b in zip(script["scenes"], new["scenes"]):
        a["narration"] = b["narration"]
    for k in ("summary", "caption", "title"):
        if new.get(k):
            script[k] = new[k]
    save_json(run / "script.json", script)
    prev = script.get("summary", "")
    print("==", d, len(" ".join(s["narration"] for s in script["scenes"]).split()), "kelime")
    print(" ".join(s["narration"] for s in script["scenes"]))
