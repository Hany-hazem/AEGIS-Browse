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

  function chatRoot() { return document.querySelector("[data-aegis-chat]"); }

  // Chat page (ADR-24): only the last messages, sender names replaced by User A/B; never page chrome or names.
  function extractChat(root) {
    const msgs = [...root.querySelectorAll("[data-aegis-msg]")].map((m) => {
      const name = m.getAttribute("data-sender") || "";
      const body = m.cloneNode(true);
      body.querySelectorAll("b, .sender, [data-sender-name]").forEach((x) => x.remove());
      return { sender: name, text: clean(body.innerText || body.textContent) };
    });
    const text = L.maskChat(msgs, 30);
    return { title: "", meta_description: "", headings: [], img_alt: [], main_text: L.cutWords(text, 12000),
             lang: (document.documentElement.lang || "").slice(0, 12), kind: "chat", text_total_chars: text.length };
  }

  function extract() {
    const d = document;
    const chat = chatRoot();
    if (chat) return extractChat(chat);
    const root = d.querySelector("article, main, [role=main]") || d.body;
    let full = clean(root ? root.innerText : "");
    // Readability finds the main text on pages without <article>/<main>; keep the plain text if it finds little (ADR-38)
    try {
      const copy = d.cloneNode(true);
      const own = copy.getElementById("aegis-cover");
      if (own) own.remove();
      const art = new Readability(copy, { charThreshold: 200 }).parse();
      const text = clean(art && art.textContent);
      if (text.length >= 500 && text.length >= full.length / 4) full = text;
    } catch (_) { /* fall back to innerText */ }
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

  // Up to 12 of the largest images not scored yet, scored in the background; flagged ones are blurred with a note.
  // scanned: img -> the src scored, so a lazy image whose placeholder src is swapped for the real one is scored again.
  const scanned = new WeakMap();
  function pickImages() {
    return [...document.images].filter((img) => scanned.get(img) !== (img.currentSrc || img.src))
      .map((img) => {
        const r = img.getBoundingClientRect();
        const w = img.naturalWidth || r.width || +img.getAttribute("width") || 0;
        const h = img.naturalHeight || r.height || +img.getAttribute("height") || 0;
        return { img, src: img.currentSrc || img.src, area: w * h, w, h };
      })
      .filter((x) => /^(https?:|data:image\/)/.test(x.src) && (x.area === 0 || (x.w >= 80 && x.h >= 80)))
      .sort((a, b) => b.area - a.area)
      .slice(0, 12);
  }

  function hide(img) {
    img.style.setProperty("filter", "blur(28px)", "important");
    img.title = "Hidden by AEGIS";
    const note = document.createElement("div");
    note.textContent = "This image was hidden by AEGIS · الصورة دي اتخبّت";
    note.setAttribute("style", "font:13px system-ui,sans-serif !important;color:#555 !important;margin:4px 0 !important");
    img.insertAdjacentElement("afterend", note);
  }

  async function scanImages() {
    const picked = pickImages();
    if (!picked.length) return null;
    picked.forEach((x) => scanned.set(x.img, x.src));
    const res = await browser.runtime.sendMessage({ type: "images.scan", srcs: picked.map((x) => x.src) });
    (res && res.results || []).forEach((r, i) => { if (r && r.flagged) hide(picked[i].img); });
    const ds = document.documentElement.dataset;  // a running total over all batches (the e2e test reads it)
    ds.aegisImagesChecked = String((+ds.aegisImagesChecked || 0) + ((res && res.signals && res.signals.images_checked) || 0));
    if (res && res.error) document.documentElement.dataset.aegisImagesError = res.error.slice(0, 200);
    return res ? res.signals : null;
  }

  async function check() {
    await whenReady();
    // give client-rendered pages a moment to put their text in the DOM
    if (clean(document.body && document.body.innerText).length < 200) await new Promise((r) => setTimeout(r, 800));
    if (covered) pauseMedia();
    const images = chatRoot() ? null : await scanImages().catch(() => null);
    const res = await browser.runtime.sendMessage({ type: "page.check", href: location.href, page: extract(), images });
    if (res && res.action === "open") { hideCover(); watchChat(); watchImages(); }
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
    if (res && res.cover === false) {  // allowlisted or cached allow: no check, but images are still scored (ADR-36)
      hideCover();
      if (!chatRoot()) whenReady().then(() => { scanImages().catch(() => {}); watchImages(); });
      return;
    }
    if (!res) { showCover(["We can't check this page right now.", "مش قادرين نتأكد من الصفحة دي دلوقتي."]); return; }
    try {
      await check();
    } catch (_) {
      showCover(["We can't check this page right now.", "مش قادرين نتأكد من الصفحة دي دلوقتي."]);
    }
  }

  // Images added after the page opened (lazy loading, infinite scroll): blur only, no new page check (ADR-36).
  // At most one batch every 3 s; pickImages skips images already scored.
  let imagesWatched = false, imageTimer = null;
  function watchImages() {
    if (imagesWatched || chatRoot() || !document.body) return;
    imagesWatched = true;
    const later = () => {
      if (imageTimer) return;
      imageTimer = setTimeout(() => { imageTimer = null; scanImages().catch(() => {}); }, 3000);
    };
    new MutationObserver(later).observe(document.body, { childList: true, subtree: true });
    document.addEventListener("load", (e) => { if (e.target && e.target.tagName === "IMG") later(); }, true);
  }

  // New chat messages: re-check the latest ones once the chat has been quiet for 2.5 s (a burst is checked as a
  // whole), but at least every 10 s while messages keep coming, and never more than every 6 s (20 checks/min).
  let chatObserver = null, chatTimer = null, chatFirst = 0, chatLast = 0;
  function watchChat() {
    const root = chatRoot();
    if (!root || chatObserver) return;
    const send = async () => {
      chatTimer = null; chatFirst = 0; chatLast = Date.now();
      try {
        await browser.runtime.sendMessage({ type: "chat.update", href: location.href, page: extractChat(root) });
      } catch (_) { /* the background shows the can't-check page itself */ }
    };
    chatObserver = new MutationObserver(() => {
      const now = Date.now();
      if (!chatFirst) chatFirst = now;
      if (chatTimer) clearTimeout(chatTimer);
      const wait = Math.max(Math.min(2500, chatFirst + 10000 - now), chatLast + 6000 - now, 0);
      chatTimer = setTimeout(send, wait);
    });
    chatObserver.observe(root, { childList: true, subtree: true });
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
