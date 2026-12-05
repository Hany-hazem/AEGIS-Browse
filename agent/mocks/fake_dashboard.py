"""Fake parent dashboard (Task 2 stand-in): reads what the parent would see, from the running API.
    uv run python -m mocks.fake_dashboard [--period week] [--date 2026-12-02] [--regenerate] [--base URL]

LOCAL ONLY: mints a parent token for the dev family with PARENT_JWT_SECRET from agent/.env."""
from __future__ import annotations

import argparse
import os

import httpx

from mocks.fake_browser import HERE

DOT = {"green": "🟢", "yellow": "🟡", "red": "🔴"}


def env(name: str) -> str:
    for line in (HERE.parent / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].split("#")[0].strip()
    return os.environ[name]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8200")
    ap.add_argument("--period", default="week", choices=["day", "week", "month", "year"])
    ap.add_argument("--date", default="")
    ap.add_argument("--regenerate", action="store_true", help="build the digest now (demo)")
    a = ap.parse_args()
    os.environ.setdefault("PARENT_JWT_SECRET", env("PARENT_JWT_SECRET"))
    from aegis.api.auth import mint_parent_jwt
    from aegis.settings import get_settings
    s = get_settings()
    h = {"Authorization": "Bearer " + mint_parent_jwt(s.dev_family_id)}
    q = f"device_id={s.dev_device_id}&period={a.period}" + (f"&date={a.date}" if a.date else "")

    with httpx.Client(base_url=a.base, timeout=90) as c:
        st = c.get(f"/v1/stats?{q}", headers=h).json()
        p, b = st["period"], st["baseline"]
        print(f"== {p['kind']} {p['from']} .. {p['to']}  ({st['days_reported']} days reported) ==")
        print(f"screen time {st['screen_time_min']['total']} min (usual {b['screen_time_min']}), "
              f"late nights {st['screen_time_min']['after_midnight_nights']} (usual {b['after_midnight_nights']}), "
              f"study {st['minutes_by_kind']['study']} min (usual {b['study_min']})")
        print(f"protection {st['protection']}  evaluator {st['evaluator']}")
        r = c.post(f"/v1/digest/regenerate?{q}", headers=h) if a.regenerate else c.get(f"/v1/digest?{q}", headers=h)
        if r.status_code == 200:
            d = r.json()
            print(f"\n-- digest ({d['language']}, by {d['generated_by']}) --")
            for ar in d["areas"]:
                print(f"  {DOT[ar['status']]} {ar['area']}: {ar['change']}")
            for line in d["sentences"]:
                print(f"  {line}")
            print(f"  tip: {d['tip']['text']}")
            if d["omitted_signals"]:
                print(f"  left out: {', '.join(d['omitted_signals'])}")
            if d["differs_from_rules"]:
                print(f"  AI differed from the rules on: {[x['signal_id'] for x in d['differs_from_rules']]}")
            if d["guard_failures"]:
                print(f"  guard failures: {d['guard_failures']}")
        else:
            print(f"\n-- digest: HTTP {r.status_code} {r.json().get('detail')} (try --regenerate)")
        al = c.get(f"/v1/alerts?device_id={s.dev_device_id}", headers=h).json()["alerts"]
        print(f"\n-- alerts: {len(al)} --")
        for x in al[:5]:
            print(f"  {x['ts'][:16]} {x['category']} {x['trigger'].get('rule')} evidence={x['evidence']['status']}")
        led = c.get(f"/v1/parent/ledger?device_id={s.dev_device_id}", headers=h).json()["entries"]
        print(f"\n-- ledger (what the teen can see was shared): {len(led)} entries --")
        for e in led[:8]:
            notes = f"  teen note: {e['teen_notes'][0]['text']}" if e["teen_notes"] else ""
            print(f"  {e['ts'][:16]} {e['kind']:18s} {e['status']:12s} {e['reason']}{notes}")


if __name__ == "__main__":
    main()
