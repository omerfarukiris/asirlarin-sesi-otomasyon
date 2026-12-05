"""Run script -> factcheck -> images -> veo for one slot (no voice/render)."""
import datetime as dt, sys
sys.path.insert(0, ".")
import huzur
from config import RUNS, save_json, load_json
date, slot = dt.date.fromisoformat(sys.argv[1]), sys.argv[2]
sp = huzur.slot_plan(date, slot)
run = RUNS / date.isoformat() / f"slot{slot}"; run.mkdir(parents=True, exist_ok=True)
script = huzur.write_script(sp, "")
script["badge"] = f"BÖLÜM {sp['part']}/{sp['parts']}"
save_json(run / "script.json", script); huzur.log("script ok")
huzur.make_images(script, run); huzur.log("images ok")
huzur.make_veo(script, run); save_json(run / "script.json", script); huzur.log("veo done")
