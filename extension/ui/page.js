// Fills the placeholder screens from keys in the URL (never the blocked site's address).
(() => {
  const q = new URLSearchParams(location.search);
  const page = document.body.dataset.page;
  const key = {
    "cant-check": "checker_unavailable",
    "rate-limited": "rate_limited",
    help: q.get("text") || "generic_block",
    blocked: AEGIS_REASON_TEXT[q.get("reason")] || "generic_block",
  }[page];
  const t = AEGIS_TEXTS[key] || AEGIS_TEXTS.generic_block;
  document.getElementById("title").textContent = { help: "We're here for you", "cant-check": "Can't check this page", "rate-limited": "Slow down", blocked: "Page blocked" }[page];
  document.getElementById("en").textContent = t.en;
  document.getElementById("ar").textContent = t.ar;
  for (const n of (q.get("hot") || "").split(",").filter((x) => /^\d{3,6}$/.test(x))) {
    const a = document.createElement("a");
    a.href = "tel:" + n; a.textContent = "📞 " + n;
    document.getElementById("hotlines").appendChild(a);
  }
  if (page === "help" && q.get("cont") === "1") {
    const b = document.createElement("a");
    b.href = "#"; b.textContent = "Continue to the page · كمّل للصفحة";
    b.addEventListener("click", (e) => { e.preventDefault(); browser.runtime.sendMessage({ type: "help.continue" }); });
    document.getElementById("links").appendChild(b);
  }
  if (page === "blocked" || page === "help") {
    for (const l of AEGIS_LINKS[q.get("links")] || AEGIS_LINKS.generic) {
      if (page === "help" && q.get("hot") && l.url.startsWith("tel:")) continue;  // hotline buttons already shown
      const a = document.createElement("a");
      a.href = l.url; a.textContent = l.title;
      document.getElementById("links").appendChild(a);
    }
  }
})();
