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
    (out / "chat.html").write_text((REPO / "demo/chat.html").read_text(encoding="utf-8"), encoding="utf-8")
    import struct, zlib
    def png(rgb):  # a plain 200x200 picture, generated here (no downloads)
        raw = b"".join(b"\x00" + bytes(rgb) * 200 for _ in range(200))
        chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d) & 0xffffffff)
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 200, 200, 8, 2, 0, 0, 0)) + \
            chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    for i, c in enumerate([(200, 60, 60), (60, 160, 90), (70, 90, 200)]):
        (out / f"img{i}.png").write_bytes(png(c))
    (out / "images.html").write_text(
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Science fair photos</title></head><body>"
        "<article><h1>Our science fair</h1><p>Photos from the school science fair: the volcano model, the plant "
        "experiment and the solar oven built by the grade 8 students.</p>"
        + "".join(f"<img src='img{i}.png' width='200' height='200' alt='project {i}'>" for i in range(3))
        + "</article></body></html>", encoding="utf-8")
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

        u = landed(visit(f"{base}/images.html"))
        n = wd.cmd("POST", "/execute/sync", {"script": "return document.documentElement.dataset.aegisImagesChecked || ''", "args": []}) \
            if u == "opened" else ""
        check("images scored by NSFWJS before the check", u == "opened" and n == "3", f"{u}, images checked: {n!r}")
        if n != "3":  # show why: errors from the extension in the browser console
            print("      image error:", wd.cmd("POST", "/execute/sync", {"script": "return document.documentElement.dataset.aegisImagesError || ''", "args": []}))
            wd.cmd("POST", "/moz/context", {"context": "chrome"})
            errs = wd.cmd("POST", "/execute/sync", {"script": (
                "const api = Cc['@mozilla.org/consoleAPI-storage;1'].getService(Ci.nsIConsoleAPIStorage).getEvents()"
                ".map(e => (e.arguments || []).map(a => String(a && a.message || a)).join(' ') + ' @ ' + (e.filename || ''));"
                "return Services.console.getMessageArray().map(m => (m.errorMessage || m.message || '') + ' @ ' + (m.sourceName || ''))"
                ".concat(api).filter(s => /moz-extension|nsfw|tensorflow|tf\\.|AEGIS/i.test(s)).slice(-12)"), "args": []})
            wd.cmd("POST", "/moz/context", {"context": "content"})
            for e in errs or []:
                print("      console:", str(e)[:300])

        def images_checked(want: str, after: float) -> str:  # images are scored after the page opens (3 s batches)
            end, n = time.time() + after, ""
            while time.time() < end:
                n = wd.cmd("POST", "/execute/sync", {"script": "return document.documentElement.dataset.aegisImagesChecked || ''", "args": []})
                if n == want:
                    break
                time.sleep(0.5)
            return n
        if u == "opened":
            wd.cmd("POST", "/execute/sync", {"script": (
                "const i = document.createElement('img'); i.src = 'img0.png?late'; i.width = 200; i.height = 200;"
                "document.body.appendChild(i);"), "args": []})
            n = images_checked("4", 10)
            check("image added after the page opened is scored", n == "4", f"images checked: {n!r}")
            wd.cmd("POST", "/execute/sync", {"script": "document.images[3].src = 'img1.png?swap';", "args": []})
            n = images_checked("5", 10)  # lazy loading swaps a placeholder src for the real one
            check("image whose src changed is scored again", n == "5", f"images checked: {n!r}")
        u = landed(visit(f"{base}/images.html"))  # second visit: cached allow, no page check
        n = images_checked("3", 6) if u == "opened" else ""
        check("images scored on a cached-allow page", u == "opened" and n == "3", f"{u}, images checked: {n!r}")

        def chat_visit() -> tuple[str, str]:
            first = landed(visit(f"{base}/chat.html"))
            end, u = time.time() + 30, ""
            while time.time() < end:  # the bullying messages arrive after ~4-9 s, then a batch check
                u = wd.cmd("GET", "/url")
                if u.startswith("moz-extension:"):
                    break
                time.sleep(0.5)
            return first, landed(u)
        first, after = chat_visit()
        check("chat opens while friendly, blocks when bullying starts", first == "opened" and "/" not in after and
              after.split("?")[0] in ("help.html", "blocked.html") and "cant-check" not in after, f"{first} -> {after}")
        first, after = chat_visit()
        check("chat repeat -> break-glass", "breakglass_care" in after, f"{first} -> {after}")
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
