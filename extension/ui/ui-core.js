// Shared UI helpers: language/RTL state, safe text rendering, and inline Lucide-style SVG icons (no emojis).
(() => {
  "use strict";

  const ICONS = {
    shield:
      '<path d="M12 2.5L19.5 5.3V11.5C19.5 16.2 16.3 19.9 12 21.7C7.7 19.9 4.5 16.2 4.5 11.5V5.3L12 2.5Z"/><path d="M9 12.2L11.2 14.4L15.3 10"/>',
    block:
      '<path d="M12 2.5L19.5 5.3V11.5C19.5 16.2 16.3 19.9 12 21.7C7.7 19.9 4.5 16.2 4.5 11.5V5.3L12 2.5Z"/><path d="M9.5 9.5L14.5 14.5M14.5 9.5L9.5 14.5"/>',
    heart:
      '<path d="M12 20.5C12 20.5 4.5 15.6 4.5 9.8C4.5 7.2 6.5 5.2 9 5.2C10.5 5.2 11.5 6 12 7C12.5 6 13.5 5.2 15 5.2C17.5 5.2 19.5 7.2 19.5 9.8C19.5 15.6 12 20.5 12 20.5Z"/>',
    phone:
      '<path d="M21 16.4V19.2C21 20.1 20.3 20.8 19.4 20.8C10.9 20.3 4.2 13.6 3.7 5.1C3.7 4.2 4.4 3.5 5.3 3.5H8.1C8.8 3.5 9.4 4 9.5 4.7L10.1 7.8C10.2 8.4 9.9 9 9.4 9.3L7.8 10.2C9 12.6 11 14.6 13.4 15.8L14.3 14.2C14.6 13.7 15.2 13.4 15.8 13.5L18.9 14.1C19.6 14.2 20.1 14.8 20.1 15.5"/>',
    wifiOff:
      '<path d="M2 8.8C4.8 6.4 8.2 5 12 5C14.5 5 16.9 5.6 19 6.7"/><path d="M5.5 12.3C7.4 10.8 9.6 10 12 10C13.3 10 14.5 10.2 15.6 10.7"/><path d="M9 15.7C9.8 15.1 10.9 14.7 12 14.7C13.1 14.7 14.2 15.1 15 15.7"/><circle cx="12" cy="19" r="0.8" fill="currentColor"/><path d="M3 3L21 21"/>',
    clock:
      '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12L15 13.8"/>',
    lock:
      '<rect x="5" y="11" width="14" height="9.5" rx="2"/><path d="M8 11V7.5C8 5.3 9.8 3.5 12 3.5C14.2 3.5 16 5.3 16 7.5V11"/>',
    eye:
      '<path d="M2.5 12C4.6 7.8 8.1 5.8 12 5.8C15.9 5.8 19.4 7.8 21.5 12C19.4 16.2 15.9 18.2 12 18.2C8.1 18.2 4.6 16.2 2.5 12Z"/><circle cx="12" cy="12" r="2.7"/>',
    check:
      '<path d="M5 12.5L9.5 17L19 7.5"/>',
    arrow:
      '<path d="M5 12H19M13.5 6.5L19 12L13.5 17.5"/>',
    external:
      '<path d="M14 4.5H19.5V10M19.5 4.5L11 13M10 6.5H6C5.2 6.5 4.5 7.2 4.5 8V18C4.5 18.8 5.2 19.5 6 19.5H16C16.8 19.5 17.5 18.8 17.5 18V14"/>',
    book:
      '<path d="M4.5 5.5C4.5 4.7 5.2 4 6 4H11.5V19.5H6C5.2 19.5 4.5 18.8 4.5 18V5.5Z"/><path d="M19.5 5.5C19.5 4.7 18.8 4 18 4H12.5V19.5H18C18.8 19.5 19.5 18.8 19.5 18V5.5Z"/>',
    bookmark:
      '<path d="M6.5 4.5H17.5V20L12 16.2L6.5 20V4.5Z"/>',
    note:
      '<path d="M5 5.5C5 4.7 5.7 4 6.5 4H17.5C18.3 4 19 4.7 19 5.5V15L14.5 19.5H6.5C5.7 19.5 5 18.8 5 18V5.5Z"/><path d="M14 19.5V15H19"/>',
    refresh:
      '<path d="M20 11A8 8 0 0 0 6.3 6.3L4 8.5M4 4V8.5H8.5"/><path d="M4 13A8 8 0 0 0 17.7 17.7L20 15.5M20 20V15.5H15.5"/>',
  };

  function svgIcon(name, { size = 18, dir = false, cls = "" } = {}) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", String(size));
    svg.setAttribute("height", String(size));
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.5");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    if (dir) svg.classList.add("icon-dir");
    if (cls) svg.classList.add(cls);
    // Safe static icon paths defined in this file only (no external/server strings).
    const doc = new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg">${ICONS[name] || ICONS.shield}</svg>`, "image/svg+xml");
    for (const node of [...doc.documentElement.childNodes]) {
      svg.appendChild(document.importNode(node, true));
    }
    return svg;
  }

  function normalizeLang(v) {
    return String(v || "").toLowerCase().startsWith("ar") ? "ar" : "en";
  }

  async function detectLang() {
    const qLang = new URLSearchParams(location.search).get("lang");
    if (qLang) return normalizeLang(qLang);
    try {
      if (typeof browser !== "undefined" && browser.storage && browser.storage.local) {
        const stored = await browser.storage.local.get("ui_lang");
        if (stored && stored.ui_lang) return normalizeLang(stored.ui_lang);
      }
      if (typeof browser !== "undefined" && browser.runtime && browser.runtime.sendMessage) {
        const cfg = await browser.runtime.sendMessage({ type: "config.get" }).catch(() => null);
        if (cfg && cfg.language) return normalizeLang(cfg.language);
      }
    } catch (_) { /* standalone preview fallback */ }
    return navigator.language && navigator.language.toLowerCase().startsWith("ar") ? "ar" : "en";
  }

  async function saveLang(lang) {
    try {
      if (typeof browser !== "undefined" && browser.storage && browser.storage.local) {
        await browser.storage.local.set({ ui_lang: lang });
      }
    } catch (_) { /* ignore in standalone mode */ }
  }

  function applyLangDoc(lang) {
    document.documentElement.lang = lang === "ar" ? "ar" : "en";
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-lang-btn]").forEach((b) => {
      b.setAttribute("aria-pressed", b.dataset.langBtn === lang ? "true" : "false");
    });
  }

  function initLangSwitch(onChange) {
    const enBtn = document.querySelector('[data-lang-btn="en"]');
    const arBtn = document.querySelector('[data-lang-btn="ar"]');
    [enBtn, arBtn].forEach((btn) => {
      if (!btn) return;
      btn.addEventListener("click", async () => {
        const next = normalizeLang(btn.dataset.langBtn);
        applyLangDoc(next);
        await saveLang(next);
        if (onChange) onChange(next);
      });
    });
  }

  function runtimeSend(msg) {
    if (typeof browser !== "undefined" && browser.runtime && browser.runtime.sendMessage) {
      return browser.runtime.sendMessage(msg);
    }
    return Promise.reject(new Error("no browser.runtime"));
  }

  function openNewTabUrl() {
    if (typeof browser !== "undefined" && browser.runtime && browser.runtime.getURL) {
      return browser.runtime.getURL("ui/newtab.html");
    }
    return "newtab.html";
  }

  function openSidebar() {
    if (typeof browser !== "undefined" && browser.sidebarAction && browser.sidebarAction.open) {
      return browser.sidebarAction.open().catch(() => {});
    }
    window.open(typeof browser !== "undefined" && browser.runtime ? browser.runtime.getURL("ui/sidebar.html") : "sidebar.html", "_blank");
    return Promise.resolve();
  }

  function formatTs(iso, lang) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    try {
      return new Intl.DateTimeFormat(lang === "ar" ? "ar-EG" : "en-GB", {
        dateStyle: "medium",
        timeStyle: "short",
        numberingSystem: "latn",
      }).format(d);
    } catch (_) {
      return d.toLocaleString();
    }
  }

  self.AegisUI = {
    svgIcon,
    normalizeLang,
    detectLang,
    saveLang,
    applyLangDoc,
    initLangSwitch,
    runtimeSend,
    openNewTabUrl,
    openSidebar,
    formatTs,
  };
})();
