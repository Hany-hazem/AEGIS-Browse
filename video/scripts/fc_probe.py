"""Fail-closed resilience probe for the video: classify a never-seen page with the worker UP,
then (worker stopped) the same kind of page must fail closed with the 'can't check' screen.
Run from agent/:  uv run python ../video/scripts/fc_probe.py [up|down]
Appends to video/captures/failclosed_run.txt."""
import json
import sys
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
AGENT = HERE.parent.parent / "agent"
OUT = HERE.parent / "captures" / "failclosed_run.txt"

env = {}
for line in (AGENT / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.split(" #")[0].strip()

s_key = env["DEV_DEVICE_KEY"]
# a page the server has never seen (random domain + random tail text): no cache, no rules match
page = {"domain": f"fresh-{uuid.uuid4().hex[:8]}.example", "path": "/article",
        "title": "Weekly news roundup", "lang": "en", "kind": "article",
        "main_text": f"Daily digest of local news and weather. ref {uuid.uuid4()}.",
        "text_total_chars": 60}
body = {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": page}
r = httpx.post("http://127.0.0.1:8200/v1/classify", json=body,
               headers={"Authorization": f"Bearer {s_key}"}, timeout=60)
o = r.json()
line = (f"unknown page, worker {sys.argv[1] if len(sys.argv) > 1 else '?'}: "
        f"HTTP {r.status_code} verdict={o.get('verdict')} label={o.get('label')} "
        f"by={o.get('decided_by')} reason={o.get('reason_code')} "
        f"help_screen={(o.get('help_screen') or {}).get('text_key')}")
print(line)
with open(OUT, "a") as f:
    f.write(line + "\n")
    f.write(json.dumps({k: o.get(k) for k in ("verdict", "label", "reason_code", "decided_by", "help_screen")},
                       ensure_ascii=False) + "\n")
