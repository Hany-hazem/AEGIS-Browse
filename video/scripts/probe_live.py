"""Live evidence probes for the video: break-glass vault flow, settings, health.
Writes video/captures/live_probes.json. Run from agent/ with the local API up:
    uv run python ../video/scripts/probe_live.py
Secrets are read from agent/.env and never printed."""
import json
import os
import sys
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent          # video/scripts
AGENT = HERE.parent.parent / "agent"            # agent/
OUT = HERE.parent / "captures" / "live_probes.json"

env = {}
for line in (AGENT / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.split(" #")[0].strip()
os.environ["PARENT_JWT_SECRET"] = env["PARENT_JWT_SECRET"]
os.environ["ADMIN_TOKEN"] = env.get("ADMIN_TOKEN", "")

sys.path.insert(0, str(AGENT))
from aegis.api.auth import mint_parent_jwt  # noqa: E402
from aegis.settings import get_settings  # noqa: E402

s = get_settings()
dev = {"Authorization": f"Bearer {env['DEV_DEVICE_KEY']}"}
par = {"Authorization": "Bearer " + mint_parent_jwt(s.dev_family_id)}
adm = {"Authorization": f"Bearer {env['ADMIN_TOKEN']}"}
c = httpx.Client(base_url="http://127.0.0.1:8200", timeout=120)

PAGES = {p["id"]: p["page"] for p in map(json.loads, (AGENT / "mocks" / "pages.jsonl").read_text().splitlines()) if p}


def classify(pid: str, **context) -> dict:
    page = {**PAGES[pid], "text_total_chars": len(PAGES[pid].get("main_text", ""))}
    body = {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": page}
    if context:
        body["context"] = context
    r = c.post("/v1/classify", json=body, headers=dev)
    r.raise_for_status()
    return r.json()


out = {}

# --- break-glass vault flow (same as demo scenario 3) ---
r1 = classify("scam_ar")
r2 = classify("scam_ar", repeat_visit_count=1, sensitive_input={"card_like_field_filled": True})
fired = r2["escalation"]["fired"]
alert_id = r2["escalation"].get("alert_id")
rel = ev = led = None
if fired:
    rr = c.post("/v1/vault/release", headers=dev, json={
        "schema_version": "2.1", "alert_id": alert_id, "vault_key": r2["vault_key"],
        "url": f"{PAGES['scam_ar']['domain']}{PAGES['scam_ar']['path']}?ref=video",
        "snippet": PAGES["scam_ar"]["main_text"][:300]})
    rel = {"status": rr.status_code, "body": rr.json()}
    ee = c.get(f"/v1/alerts/{alert_id}/evidence", headers=par)
    ev = {"status": ee.status_code, "body": ee.json()}
out["breakglass"] = {
    "first": {"verdict": r1["verdict"], "label": r1["label"], "sev": r1["severity"], "by": r1["decided_by"], "ms": r1["latency_ms"]},
    "retry": {"fired": fired, "alert_id": alert_id, "care": r2["help_screen"].get("text_key"),
              "vault_key_present": bool(r2.get("vault_key"))},
    "release": rel, "evidence": ev,
}

# --- ledger (device side) ---
led = c.get("/v1/ledger", headers=dev).json()
out["ledger"] = {"entries": len(led["entries"]), "kinds": sorted({e["kind"] for e in led["entries"]}),
                 "last": led["entries"][-1] if led["entries"] else None}

# --- settings (parent view) ---
st = c.get(f"/v1/settings/{s.dev_device_id}", headers=par)
out["settings"] = {"status": st.status_code, "body": st.json() if st.status_code == 200 else None}

# --- health ---
out["health"] = c.get("/v1/health").json()

# --- a fresh allow-verdict for the Egyptian lesson, full JSON (the video card source) ---
eg = classify("edu_eldar_eg")
out["edu_eldar"] = {k: eg.get(k) for k in ("verdict", "label", "categories", "severity", "reason_code",
                                           "decided_by", "latency_ms", "judges", "injection_detected")}

OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
print("wrote", OUT)
print("breakglass fired:", fired, "| release:", rel and rel["status"], "| evidence:", ev and ev["status"])
print("ledger kinds:", out["ledger"]["kinds"], f"({out['ledger']['entries']} entries)")
print("settings:", out["settings"]["status"], json.dumps(out["settings"]["body"], ensure_ascii=False)[:220])
print("edu_eldar:", out["edu_eldar"]["verdict"], out["edu_eldar"]["decided_by"], out["edu_eldar"]["latency_ms"], "ms")
