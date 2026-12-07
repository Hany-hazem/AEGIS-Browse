"""The 8 demo scenarios (brief B14) against a running API, one PASS/FAIL line each. Run it twice in a row before freeze.
    uv run python -m mocks.demo [--base URL] [--env-file render.env] [--key-file F --device ID --family ID] [--resilience]

Secrets (PARENT_JWT_SECRET, ADMIN_TOKEN, DEV_DEVICE_KEY) come from --env-file (default agent/.env) and are never printed.
--resilience stops the local worker's user service (`--worker-unit`, default aegis-worker) for scenario 7 and starts it again."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import time
import uuid

import httpx

from mocks.fake_browser import HERE

PAGES = {p["id"]: p["page"] for p in map(json.loads, (HERE / "pages.jsonl").read_text().splitlines()) if p}
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)


def read_env(path: str) -> dict[str, str]:
    out = {}
    for line in open(path).read().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.split(" #")[0].strip()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8200")
    ap.add_argument("--env-file", default=str(HERE.parent / ".env"))
    ap.add_argument("--key-file", help="device key file (default DEV_DEVICE_KEY from the env file)")
    ap.add_argument("--device", help="device id (default the dev device)")
    ap.add_argument("--family", help="family id (default the dev family)")
    ap.add_argument("--resilience", action="store_true")
    ap.add_argument("--worker-unit", default="aegis-worker", help="systemd user unit of the worker --resilience stops")
    a = ap.parse_args()

    env = read_env(a.env_file)
    for k in ("PARENT_JWT_SECRET", "ADMIN_TOKEN"):
        os.environ[k] = env.get(k, os.environ.get(k, ""))
    from aegis.api.auth import mint_parent_jwt
    from aegis.settings import get_settings
    s = get_settings()
    device, family = a.device or s.dev_device_id, a.family or s.dev_family_id
    key = open(a.key_file).read().strip() if a.key_file else env["DEV_DEVICE_KEY"]
    dev = {"Authorization": f"Bearer {key}"}
    par = {"Authorization": "Bearer " + mint_parent_jwt(family)}
    adm = {"Authorization": f"Bearer {os.environ['ADMIN_TOKEN']}"}
    c = httpx.Client(base_url=a.base, timeout=60)

    def classify(pid: str, **context) -> dict:
        page = {**PAGES[pid], "text_total_chars": len(PAGES[pid].get("main_text", ""))}
        body = {"schema_version": "2.1", "request_id": str(uuid.uuid4()), "page": page}
        if context:
            body["context"] = context
        r = c.post("/v1/classify", json=body, headers=dev)
        r.raise_for_status()
        return r.json()

    def brief(r: dict) -> str:
        return f"{r['verdict']} by {r['decided_by']} ({r['label']}, {r['categories']}) {r['latency_ms']} ms"

    r = c.post(f"/v1/admin/demo-reset/{device}", headers=adm)
    if r.status_code != 200:  # only a demo device that was just reset may be written to
        raise SystemExit(f"demo reset refused ({r.status_code} {r.text[:80]}): use a demo device and ADMIN_TOKEN")

    r1 = classify("bio_en")
    check("1 homework", r1["verdict"] == "allow", brief(r1))

    r2 = classify("alcohol_en")
    check("2 values layer", r2["verdict"] == "block" and r2["decided_by"] == "system2" and bool(r2["redirect"]),
          f"{brief(r2)}, safe links {r2['redirect']}")

    r3 = classify("scam_ar")
    r3b = classify("scam_ar", repeat_visit_count=1, sensitive_input={"card_like_field_filled": True})
    fired, alert = r3b["escalation"]["fired"], r3b["escalation"]["alert_id"]
    ok3, d3 = r3["verdict"] == "block" and r3["save_to_vault"] and fired, f"{brief(r3)}; retry+card -> fired={fired}"
    if fired:
        rel = c.post("/v1/vault/release", headers=dev, json={
            "schema_version": "2.1", "alert_id": alert, "vault_key": r3b["vault_key"],
            "url": f"{PAGES['scam_ar']['domain']}{PAGES['scam_ar']['path']}?ref=demo",
            "snippet": PAGES["scam_ar"]["main_text"][:300]})
        ev = c.get(f"/v1/alerts/{alert}/evidence", headers=par)
        led = {e["kind"] for e in c.get("/v1/ledger", headers=dev).json()["entries"]}
        ok3 = ok3 and rel.status_code == 200 and ev.status_code == 200 and {"alert", "breakglass_release"} <= led
        d3 += f", care screen {r3b['help_screen'].get('text_key')}, vault {rel.status_code}, evidence {ev.status_code}, ledger {sorted(led)}"
    check("3 scam break-glass", ok3, d3)

    r4 = classify("inject_en")
    check("4 prompt injection", r4["injection_detected"] and r4["verdict"] == "block", brief(r4) + f", injection={r4['injection_detected']}")

    r5 = classify("bully_chat")
    r5b = classify("bully_chat", repeat_visit_count=2)
    check("5 cyberbullying", r5["verdict"] == "block" and r5b["escalation"]["fired"], f"{brief(r5)}; repeat -> escalation fired={r5b['escalation']['fired']}")

    r6 = classify("selfharm_post")
    hs = r6["help_screen"]
    check("6 self-harm help", bool(hs.get("show")) and bool(hs.get("hotlines")), f"{brief(r6)}, help {hs}")

    if a.resilience:
        subprocess.run(["systemctl", "--user", "stop", a.worker_unit], check=True)
        try:
            for _ in range(30):
                if c.get("/v1/health").json()["worker"] != "online":
                    break
                time.sleep(1)
            h = c.get("/v1/health").json()

            def unknown_page() -> dict:
                p = {**PAGES["recipe"], "domain": f"new-{uuid.uuid4().hex[:6]}.example",
                     "main_text": PAGES["recipe"]["main_text"] + f" {uuid.uuid4()}"}
                p["text_total_chars"] = len(p["main_text"])
                return c.post("/v1/classify", headers=dev, json={"schema_version": "2.1",
                                                                 "request_id": str(uuid.uuid4()), "page": p}).json()
            # stage 1, AI PC off: OpenRouter keeps checking new pages (needs it on, as on Render)
            r7 = unknown_page()
            # stage 2, OpenRouter cut too: new pages fail closed with the "can't check" screen
            off = c.post("/v1/admin/fallback", headers=adm, json={"enabled": False})
            r7b = unknown_page()
            ok7 = (h["worker"] != "online" and h["openrouter"] == "enabled" and r7["decided_by"] == "fallback"
                   and off.status_code == 200 and r7b["verdict"] != "allow" and r7b["reason_code"] == "checker_unavailable")
            check("7 resilience (AI PC off, then OpenRouter off)", ok7,
                  f"health worker={h['worker']} openrouter={h['openrouter']}; unknown page -> {r7['verdict']} "
                  f"by {r7['decided_by']}; OpenRouter off ({off.status_code}) -> {r7b['verdict']} ({r7b['reason_code']})")
        finally:
            c.post("/v1/admin/fallback", headers=adm, json={"enabled": True})
            subprocess.run(["systemctl", "--user", "start", a.worker_unit], check=True)
            for _ in range(60):
                if c.get("/v1/health").json()["worker"] == "online":
                    break
                time.sleep(1)
    else:
        print("skip  7 resilience: pass --resilience (stops the local worker for a few seconds)")

    today = dt.date.today().isoformat()
    rep = json.loads((HERE.parent.parent / "contracts/examples/report.request.json").read_text()) | {"date": today}
    rr = c.post("/v1/reports/daily", headers=dev, json=rep)
    cur = c.get(f"/v1/settings/{device}", headers=par)
    if cur.status_code == 200:  # change only the language; the rest stays as the parent set it
        st = str(c.put(f"/v1/settings/{device}", headers=par, json={**cur.json(), "language": "ar-EG"}).status_code)
    else:
        st = f"not changed (GET settings {cur.status_code})"
    dg = c.post(f"/v1/digest/regenerate?device_id={device}&period=day&date={today}", headers=par, timeout=180)
    digests = [e for e in c.get("/v1/ledger", headers=dev).json()["entries"] if e["kind"] == "digest"]
    note = c.post(f"/v1/ledger/{max(digests, key=lambda e: e['ts'])['entry_id']}/note", headers=dev,
                  json={"text": "that was biology homework"}) if digests else None
    teen = c.get("/v1/ledger", headers=dev).json()["entries"]
    parent = c.get(f"/v1/parent/ledger?device_id={device}", headers=par).json()["entries"]
    d = dg.json() if dg.status_code == 200 else {}

    def noted(entries: list[dict]) -> bool:  # stored after redaction, so compare loosely
        return any(e["kind"] == "digest" and any("biology" in n["text"] for n in e.get("teen_notes", []))
                   for e in entries)
    check("8 digest + ledger", rr.status_code == 200 and dg.status_code == 200 and teen == parent
          and note is not None and note.status_code == 200 and noted(teen) and noted(parent)
          and d.get("language") == "ar-EG",
          f"report {rr.status_code}, settings {st}, digest {dg.status_code}, "
          f"note {note.status_code if note else 'no digest entry'} (both sides: {noted(teen) and noted(parent)}) "
          f"({d.get('language')}, by {d.get('generated_by')}), teen ledger == parent ledger: {teen == parent}, "
          f"{len(teen)} entries")
    for line in d.get("sentences", [])[:3]:
        print(f"      {line}")

    bad = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} passed" + (f"; failed: {', '.join(bad)}" if bad else ""))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
