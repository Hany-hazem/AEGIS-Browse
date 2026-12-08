// Content script, top frame only, at document_start (brief Task 4 §4.5, 4.7).
// Covers the page at once (fail closed), asks the background whether this page needs a check, extracts the text
// when the DOM is ready, and sends only a yes/no when a card number is typed. Never sends what was typed.
(() => {
  "use strict";
  const L = self.AegisLib;
  let cover = null, covered = false, cardSent = false;

  function shieldSvg() {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 64 64");
    svg.setAttribute("width", "40");
    svg.setAttribute("height", "40");
    svg.setAttribute("fill", "none");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("style", "display:block;margin:0 auto 4px");
    const p1 = document.createElementNS(ns, "path");
    p1.setAttribute("d", "M32 6L52 13.5V30.5C52 43.2 43.4 53.1 32 58C20.6 53.1 12 43.2 12 30.5V13.5L32 6Z");
    p1.setAttribute("fill", "#0F4C5C");
    const p2 = document.createElementNS(ns, "path");
    p2.setAttribute("d", "M23.5 32.5L29.5 38.5L41.5 25.5");
    p2.setAttribute("stroke", "#F8FAFC");
    p2.setAttribute("stroke-width", "4.2");
    p2.setAttribute("stroke-linecap", "round");
    p2.setAttribute("stroke-linejoin", "round");
    svg.appendChild(p1);
    svg.appendChild(p2);
    return svg;
  }

  function showCover(text) {
    if (!cover) {
      cover = document.createElement("div");
      cover.id = "aegis-cover";
      cover.setAttribute("style", [
        "position:fixed", "inset:0", "z-index:2147483647", "background:#f6f4ee", "color:#18181b",
        "display:flex", "align-items:center", "justify-content:center", "padding:24px",
        "font:500 16px/1.55 system-ui,-apple-system,sans-serif", "text-align:center", "box-sizing:border-box",
      ].map((x) => x + " !important").join(";"));
    }
    cover.textContent = "";
    const card = document.createElement("div");
    card.setAttribute("style", [
      "max-width:420px", "width:100%", "background:#ffffff", "color:#18181b",
      "border:1px solid rgba(24,24,27,0.1)", "border-radius:16px", "padding:28px 24px",
      "box-shadow:0 8px 24px rgba(15,23,42,0.06)", "display:flex", "flex-direction:column",
      "align-items:center", "gap:10px", "box-sizing:border-box",
    ].map((x) => x + " !important").join(";"));
    card.appendChild(shieldSvg());

    const lines = text || ["Checking this page...", "بنتأكد من الصفحة دي..."];
    lines.forEach((line, idx) => {
      const p = document.createElement("div");
      p.textContent = line;
      if (idx === 1 || /[\u0600-\u06FF]/.test(line)) {
        p.setAttribute("dir", "rtl");
        p.setAttribute("lang", "ar");
      }
      p.setAttribute("style", (idx === 0
        ? ["font:600 18px/1.35 system-ui,-apple-system,sans-serif", "color:#18181b", "margin:0"]
        : ["font:400 15px/1.6 system-ui,-apple-system,sans-serif", "color:#4a4a52", "margin:0"]
      ).map((x) => x + " !important").join(";"));
      card.appendChild(p);
    });
    cover.appendChild(card);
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
    note.setAttribute("style", [
      "display:inline-block", "margin:6px 0", "padding:4px 10px", "border-radius:6px",
      "background:rgba(24,24,27,0.88)", "color:#f8fafc", "border:1px solid rgba(255,255,255,0.14)",
      "font:500 12px/1.45 system-ui,-apple-system,sans-serif", "letter-spacing:0",
    ].map((x) => x + " !important").join(";"));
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
