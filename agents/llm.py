"""Run a team role through `claude -p` and get JSON back."""
import json
import re
import subprocess

from config import PROMPTS, ROOT


def run_role(role: str, task: str, tools=(), timeout=900, cwd=None) -> dict:
    system = (PROMPTS / f"{role}.md").read_text()
    common = (PROMPTS / "_ortak.md").read_text()
    prompt = f"{common}\n\n{system}\n\n---\n# GÖREV\n{task}\n\nSadece istenen JSON'u ```json bloğu içinde döndür."
    cmd = ["claude", "-p", "--output-format", "json", "--model", "opus"]
    if tools:
        cmd += ["--allowedTools", ",".join(tools)]
    else:
        cmd += ["--allowedTools", ""]
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=cwd or ROOT)
    if r.returncode != 0:
        raise RuntimeError(f"{role} failed: {r.stderr[-400:]}")
    out = json.loads(r.stdout)
    text = out.get("result", "")
    m = re.search(r"```json\s*(.*?)```", text, re.S)
    body = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        try:  # a second JSON object or a note after the first one ("Extra data"): take the first object
            start = text.find("{") if not m else 0
            return json.JSONDecoder().raw_decode((body if m else text[start:]).lstrip())[0]
        except (json.JSONDecodeError, ValueError):
            raise RuntimeError(f"{role} returned invalid JSON: {e}: {body[:300]}")
