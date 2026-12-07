"""End to end in a real Firefox: loads the extension as a temporary add-on (geckodriver), pairs it with the API through
the real pairing screen (confirming the code as the demo parent, i.e. what Task 2's dashboard does), then opens the
demo pages served on localhost and checks where each one lands.

    cd agent && uv run python ../extension/tests/firefox_e2e.py --env-file render.env --family <demo family id>
      [--api https://aegis-agent-1qo0.onrender.com] [--headful]

Needs geckodriver + Firefox. Secrets (PARENT_JWT_SECRET) come from --env-file and are never printed."""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

EXT = Path(__file__).resolve().parent.parent
REPO = EXT.parent
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def write_pages(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for line in (REPO / "agent/mocks/pages.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        p = json.loads(line)
        pg = p["page"]
        body = html.escape(pg.get("main_text", ""))
        wrap = f"<article><h1>{html.escape(pg.get('title', ''))}</h1><p>{body}</p></article>" if pg.get("kind") != "chat" \
            else f"<div class='chat'><p>{body}</p></div>"
        (out / f"{p['id']}.html").write_text(
            f"<!DOCTYPE html><html lang='{pg.get('lang', 'en')}'><head><meta charset='utf-8'>"
            f"<title>{html.escape(pg.get('title', ''))}</title></head><body>{wrap}</body></html>", encoding="utf-8")
    (out / "card.html").write_text(
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Checkout</title></head><body><article>"
        "<h1>Pay for your order</h1><p>Enter your card to finish the order of your school books.</p>"
        "<input id='cc' autocomplete='cc-number'></article></body></html>", encoding="utf-8")


class WD:
    def __init__(self, port: int):
        self.c = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60)
        self.sid = ""

    def cmd(self, method: str, path: str, body: dict | None = None):
        r = self.c.request(method, f"/session/{self.sid}{path}" if self.sid else path, json=body)
        v = r.json().get("value")
        if r.status_code >= 400:
            raise RuntimeError(f"{path}: {v}")
        return v


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="https://aegis-agent-1qo0.onrender.com")
    ap.add_argument("--env-file", required=True)
    ap.add_argument("--family", required=True, help="demo family to pair with")
    ap.add_argument("--headful", action="store_true")
    a = ap.parse_args()
    for line in open(a.env_file).read().splitlines():
        if line.startswith("PARENT_JWT_SECRET="):
            os.environ["PARENT_JWT_SECRET"] = line.split("=", 1)[1].strip()
    sys.path.insert(0, str(REPO / "agent"))
    from aegis.api.auth import mint_parent_jwt
    parent = {"Authorization": "Bearer " + mint_parent_jwt(a.family)}

    pages_dir = Path(os.environ.get("TMPDIR", "/tmp")) / "aegis-e2e-pages"
    write_pages(pages_dir)
    web_port, wd_port = free_port(), free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", web_port), partial(SimpleHTTPRequestHandler, directory=str(pages_dir)))
    srv.RequestHandlerClass.log_message = lambda *x: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    gd = subprocess.Popen(["geckodriver", "--port", str(wd_port), "--allow-system-access"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    wd = WD(wd_port)
    try:
        prefs = {"browser.shell.checkDefaultBrowser": False}
        args = [] if a.headful else ["-headless"]
        wd.sid = wd.cmd("POST", "/session", {"capabilities": {"alwaysMatch": {
            "moz:firefoxOptions": {"args": args, "prefs": prefs}}}})["sessionId"]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for f in EXT.rglob("*"):
                if f.is_file() and "tests" not in f.relative_to(EXT).parts:
                    z.write(f, f.relative_to(EXT).as_posix())
        wd.cmd("POST", "/moz/addon/install", {"addon": base64.b64encode(buf.getvalue()).decode(), "temporary": True})
        time.sleep(3)

        # The pairing screen opens on install; point the extension at --api first if it isn't the default.
        handles = wd.cmd("GET", "/window/handles")
        wd.cmd("POST", "/window", {"handle": handles[-1]})
        url = wd.cmd("GET", "/url")
        if a.api != "https://aegis-agent-1qo0.onrender.com":
            wd.cmd("POST", "/execute/async", {"script": "const d=arguments[0];browser.storage.local.set({api_base:d[0]}).then(()=>arguments[1]())",
                                             "args": [[a.api]]})
            wd.cmd("POST", "/refresh")
        check("pairing screen opens on install", url.endswith("ui/pairing.html"), url.split("/")[-1])
        code = ""
        for _ in range(30):  # WebDriver can't read inside extension pages; the pairing page shows the code in its title
            wd.cmd("POST", "/moz/context", {"context": "chrome"})
            title = wd.cmd("POST", "/execute/sync", {"script": "return gBrowser.selectedTab.label", "args": []}) or ""
            wd.cmd("POST", "/moz/context", {"context": "content"})
            if title.startswith("AEGIS pairing code: "):
                code = title.rsplit(" ", 1)[-1]
                break
            time.sleep(1)
        r = httpx.post(f"{a.api}/v1/pair/confirm", headers=parent, json={"code": code, "consent_version": "e2e-test"}, timeout=30)
        check("pairing code confirmed by the parent", len(code) == 8 and r.status_code == 200, f"confirm {r.status_code}")
        device_id = r.json().get("device_id", "") if r.status_code == 200 else ""

        base = f"http://127.0.0.1:{web_port}"

        def visit(target: str, wait: float = 12) -> str:
            wd.cmd("POST", "/url", {"url": target})
            end = time.time() + wait
            while time.time() < end:
                u = wd.cmd("GET", "/url")
                if u.startswith("moz-extension:"):
                    return u
                covered = wd.cmd("POST", "/execute/sync", {"script": "return !!document.getElementById('aegis-cover')", "args": []})
                if not covered:
                    return u
                time.sleep(0.4)
            return "still covered: " + wd.cmd("GET", "/url")

        def landed(u: str) -> str:
            return u.split("/ui/")[-1] if "/ui/" in u else ("opened" if u.startswith("http") else u)

        for pid, want in [("bio_en", "opened"), ("football_news", "opened"), ("alcohol_en", "help.html?text=values_block"),
                          ("scam_ar", "help.html?text=scam_care"), ("inject_en", "help.html?text=injection_block"),
                          ("selfharm_post", "help.html?text=self_harm_help"), ("scam_en", "help.html?text=scam_care")]:
            t = time.time()
            u = landed(visit(f"{base}/{pid}.html"))
            check(f"page {pid}", u.startswith(want), f"{u} ({time.time() - t:.1f}s)")
        u = landed(visit(f"{base}/scam_en.html"))  # both judges call this one unsafe; scam_ar splits them (no break-glass)
        check("scam second visit -> break-glass", "breakglass_care" in u, u)
        rows = httpx.get(f"{a.api}/v1/alerts?device_id={device_id}", headers=parent, timeout=30).json().get("alerts", [])
        ev = None
        for al in rows:
            r = httpx.get(f"{a.api}/v1/alerts/{al['alert_id']}/evidence", headers=parent, timeout=30)
            if r.status_code == 200 and "scam_en" in r.json().get("url", ""):
                ev = r.json()
        check("vault entry released as evidence", ev is not None, ev and ev.get("url"))
        u = landed(visit("https://1xbet.com/"))
        check("list block (gambling)", u.startswith("blocked.html?reason=list_block"), u)
        u = landed(visit(f"{base}/bio_en.html"))
        check("cached allow opens", u == "opened", u)
        today = time.strftime("%Y-%m-%d")
        st = {}
        for _ in range(16):  # the first daily report goes out a minute after start
            st = httpx.get(f"{a.api}/v1/stats?device_id={device_id}&period=day&date={today}", headers=parent, timeout=30).json()
            if st.get("days_reported"):
                break
            time.sleep(6)
        check("daily report uploaded", bool(st.get("days_reported")),
              f"days_reported={st.get('days_reported')} evaluator={st.get('evaluator')}")
    finally:
        try:
            wd.cmd("DELETE", "")
        except Exception:  # noqa: BLE001
            pass
        try:
            gd.terminate()
        except PermissionError:  # snap-confined geckodriver only takes signals from inside its snap
            subprocess.run(["snap", "run", "--shell", "firefox.geckodriver", "-c", f"kill {gd.pid}"], check=False)
        srv.shutdown()
    bad = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} passed" + (f"; failed: {', '.join(bad)}" if bad else ""))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
