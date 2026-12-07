// Content script, top frame only, at document_start (brief Task 4 §4.5, 4.7).
// Covers the page at once (fail closed), asks the background whether this page needs a check, extracts the text
// when the DOM is ready, and sends only a yes/no when a card number is typed. Never sends what was typed.
(() => {
  "use strict";
  const L = self.AegisLib;
  let cover = null, covered = false, cardSent = false;

  function showCover(text) {
    if (!cover) {
      cover = document.createElement("div");
      cover.id = "aegis-cover";
      cover.setAttribute("style", [
        "position:fixed", "inset:0", "z-index:2147483647", "background:#0f1720", "color:#e6edf3",
        "display:flex", "flex-direction:column", "align-items:center", "justify-content:center", "gap:12px",
        "font:500 20px/1.5 system-ui,sans-serif", "text-align:center",
      ].map((x) => x + " !important").join(";"));
    }
    cover.textContent = "";
    for (const line of text || ["Checking this page...", "بنتأكد من الصفحة دي..."]) {
      const p = document.createElement("div");
      p.textContent = line;
      cover.appendChild(p);
    }
    if (!cover.isConnected) document.documentElement.appendChild(cover);
    covered = true;
    pauseMedia();
  }

  function hideCover() {
    covered = false;
    if (cover) cover.remove();
  }

  function pauseMedia() {
    document.querySelectorAll("video, audio").forEach((m) => { try { m.pause(); } catch (_) {} });
  }
  document.addEventListener("play", (e) => { if (covered && e.target.pause) e.target.pause(); }, true);

  function clean(s) { return String(s || "").replace(/\s+/g, " ").trim(); }

  function extract() {
    const d = document;
    const root = d.querySelector("article, main, [role=main]") || d.body;
    const full = clean(root ? root.innerText : "");
    const meta = d.querySelector('meta[name="description"], meta[property="og:description"]');
    const ogType = d.querySelector('meta[property="og:type"]');
    const headings = [...d.querySelectorAll("h1, h2, h3")].map((h) => clean(h.innerText).slice(0, 200)).filter(Boolean).slice(0, 50);
    const alts = [...d.images].map((i) => clean(i.alt).slice(0, 200)).filter(Boolean).slice(0, 100);
    const isArticle = !!d.querySelector("article") || (ogType && ogType.content === "article");
    return {
      title: clean(d.title).slice(0, 500),
      meta_description: clean(meta && meta.content).slice(0, 1000),
      headings, img_alt: alts,
      main_text: L.cutWords(full, 12000),
      lang: (d.documentElement.lang || "").slice(0, 12),
      kind: isArticle ? "article" : "other",
      text_total_chars: full.length,
    };
  }

  function whenReady() {
    return new Promise((resolve) => {
      if (document.readyState !== "loading") resolve();
      else document.addEventListener("DOMContentLoaded", () => resolve(), { once: true });
    });
  }

  async function check() {
    await whenReady();
    // give client-rendered pages a moment to put their text in the DOM
    if (clean(document.body && document.body.innerText).length < 200) await new Promise((r) => setTimeout(r, 800));
    if (covered) pauseMedia();
    const res = await browser.runtime.sendMessage({ type: "page.check", href: location.href, page: extract() });
    if (res && res.action === "open") hideCover();
    // "redirect": the background navigates the tab to the right AEGIS page
  }

  async function start() {
    showCover();
    let res;
    try {
      res = await browser.runtime.sendMessage({ type: "page.start", href: location.href });
    } catch (_) {
      res = null;
    }
    if (res && res.cover === false) { hideCover(); return; }
    if (!res) { showCover(["We can't check this page right now.", "مش قادرين نتأكد من الصفحة دي دلوقتي."]); return; }
    try {
      await check();
    } catch (_) {
      showCover(["We can't check this page right now.", "مش قادرين نتأكد من الصفحة دي دلوقتي."]);
    }
  }

  // Card-number signal: true/false only.
  document.addEventListener("input", (e) => {
    const el = e.target;
    if (cardSent || !el || el.tagName !== "INPUT") return;
    const ac = (el.getAttribute("autocomplete") || "").toLowerCase();
    if (L.looksLikeCard(el.value) || (ac.includes("cc-number") && String(el.value).replace(/\D/g, "").length >= 13)) {
      cardSent = true;
      browser.runtime.sendMessage({ type: "card.filled", href: location.href, page: extract() }).catch(() => {});
    }
  }, true);

  // Single-page apps: the background asks for a new check when the cleaned path changes.
  browser.runtime.onMessage.addListener((msg) => {
    if (msg && msg.type === "recheck") {
      cardSent = false;
      showCover();
      check().catch(() => showCover(["We can't check this page right now.", "مش قادرين نتأكد من الصفحة دي دلوقتي."]));
    }
  });

  start();
})();
