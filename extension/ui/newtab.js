// Custom New-Tab Study Home (brief_task3.md §3): study shortcuts + Firefox bookmarks + ledger shortcut.
(() => {
  "use strict";
  const U = self.AegisUI;
  const $ = (id) => document.getElementById(id);

  const COPY = {
    en: {
      pageTitle: "New Tab — AEGIS",
      heading: "Study & safe browsing",
      ledgerBtn: "What My Parent Sees",
      studyHeading: "Study shortcuts",
      studyMeta: "Always open without waiting",
      bmHeading: "Bookmarks",
      bmEmpty: "Bookmarks you save in AEGIS will appear here for quick access.",
      trustHeading: "How AEGIS works for you",
      trustFacts: [
        { icon: "shield", text: "Unknown pages are checked before they open. Study shortcuts open right away." },
        { icon: "lock", text: "Only safety labels and daily counts are saved — never your searches or page history." },
        { icon: "eye", text: "Open What My Parent Sees anytime to read the exact report and add your own note." },
      ],
      statusChecking: "Checking protection status…",
      statusOnline: "Safety checker online",
      statusStandby: "Checker standby — study sites still open",
      statusUnpaired: "Not paired yet — open setup",
      searchPlaceholder: "Search safely or type an address",
      safeTag: "SafeSearch on",
      ads: (n) => `${n} ${n === 1 ? "ad" : "ads"} blocked today`,
      beta: "Beta",
      update: (v) => `AEGIS ${v} is out: download`,
      profile: { "8-12": "Child profile", "13-15": "Teen profile", "16-17": "Teen profile" },
    },
    ar: {
      pageTitle: "صفحة جديدة — AEGIS",
      heading: "مساحة الدراسة والتصفح الآمن",
      ledgerBtn: "اللي أهلك بيشوفوه",
      studyHeading: "روابط الدراسة",
      studyMeta: "بتفتح فوراً من غير انتظار",
      bmHeading: "المفضلة",
      bmEmpty: "المواقع اللي هتحفظها في المفضلة هتظهر هنا للوصول السريع.",
      trustHeading: "إزاي AEGIS بيشتغل معاك",
      trustFacts: [
        { icon: "shield", text: "الصفحات الجديدة بتتفحص قبل ما تفتح، ومواقع الدراسة بتفتح فوراً." },
        { icon: "lock", text: "النظام بيحفظ تصنيفات وأرقام يومية بس — مفيش سجل تصفح أو بحث بيتبعت." },
        { icon: "eye", text: "تقدر تفتح «اللي أهلك بيشوفوه» في أي وقت وتضيف ملاحظتك." },
      ],
      statusChecking: "بنتأكد من حالة الحماية…",
      statusOnline: "نظام الحماية متصل وجاهز",
      statusStandby: "الفحص في وضع الاستعداد — مواقع الدراسة شغالة",
      statusUnpaired: "لسه ما اتربطش — افتح صفحة الإعداد",
      searchPlaceholder: "دوّر بأمان أو اكتب عنوان موقع",
      safeTag: "البحث الآمن شغال",
      ads: (n) => `${n} إعلان اتقفل النهارده`,
      beta: "تجريبي",
      update: (v) => `نسخة AEGIS ${v} نزلت: نزّلها`,
      profile: { "8-12": "ملف طفل", "13-15": "ملف مراهق", "16-17": "ملف مراهق" },
    },
  };

  let currentLang = "en";
  let statusState = "checking";
  let bookmarks = [];
  let ageBand = "";
  let adsBlocked = 0;
  let update = null;

  function flattenBookmarks(nodes, out = []) {
    for (const n of nodes || []) {
      if (n.url && /^https?:\/\//i.test(n.url)) {
        out.push({ title: n.title || n.url, url: n.url });
      }
      if (n.children) flattenBookmarks(n.children, out);
      if (out.length >= 16) break;
    }
    return out;
  }

  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ""); } catch (_) { return ""; }
  }

  function render() {
    const c = COPY[currentLang] || COPY.en;
    U.applyLangDoc(currentLang);
    document.title = c.pageTitle;

    try {
      $("nt-date").textContent = new Intl.DateTimeFormat(currentLang === "ar" ? "ar-EG" : "en-GB", {
        weekday: "long", day: "numeric", month: "long", numberingSystem: "latn",
      }).format(new Date());
    } catch (_) {
      $("nt-date").textContent = new Date().toDateString();
    }

    $("nt-heading").textContent = c.heading;
    $("nt-q").placeholder = c.searchPlaceholder;
    $("nt-safe-tag").textContent = c.safeTag;
    $("nt-beta").textContent = c.beta;
    const up = $("nt-update");
    up.hidden = !update;
    if (update) {
      up.textContent = c.update(update.latest);
      up.href = /^https:\/\//.test(update.url) ? update.url : "about:blank";  // the server's link, https only
    }
    $("nt-ads").hidden = !adsBlocked;
    $("nt-ads").textContent = adsBlocked ? c.ads(adsBlocked) : "";
    const prof = $("nt-profile");
    prof.hidden = !c.profile[ageBand];
    prof.textContent = c.profile[ageBand] ? `${c.profile[ageBand]} · ${ageBand.replace("-", "–")}` : "";
    const ledgerBtn = $("open-ledger-btn");
    ledgerBtn.textContent = "";
    ledgerBtn.appendChild(U.svgIcon("eye", { size: 16 }));
    const lbl = document.createElement("span");
    lbl.textContent = c.ledgerBtn;
    ledgerBtn.appendChild(lbl);

    const dot = $("nt-dot");
    const statusText = $("nt-status-text");
    dot.className = "status-dot";
    statusText.textContent = "";
    if (statusState === "online") {
      dot.classList.add("status-dot--ok");
      statusText.textContent = c.statusOnline;
    } else if (statusState === "unpaired") {
      dot.classList.add("status-dot--danger");
      const link = document.createElement("a");
      link.className = "nt-status-link";
      link.href = "pairing.html";
      link.textContent = c.statusUnpaired;
      statusText.appendChild(link);
    } else if (statusState === "standby") {
      statusText.textContent = c.statusStandby;
    } else {
      statusText.textContent = c.statusChecking;
    }

    $("study-heading").textContent = c.studyHeading;
    $("study-meta").textContent = c.studyMeta;
    const grid = $("study-grid");
    grid.textContent = "";
    for (const s of AEGIS_STUDY_LINKS) {
      const a = document.createElement("a");
      a.className = "study-card";
      a.href = s.url;

      const top = document.createElement("div");
      top.className = "study-card-top";
      top.appendChild(U.svgIcon("book", { size: 18 }));
      const dom = document.createElement("span");
      dom.className = "study-domain mono";
      dom.textContent = s.domain;
      top.appendChild(dom);

      const title = document.createElement("span");
      title.className = "study-title";
      title.textContent = currentLang === "ar" ? s.titleAr : s.title;

      const desc = document.createElement("span");
      desc.className = "study-desc";
      desc.textContent = currentLang === "ar" ? s.descAr : s.desc;

      a.appendChild(top);
      a.appendChild(title);
      a.appendChild(desc);
      grid.appendChild(a);
    }

    $("bm-heading").textContent = c.bmHeading;
    $("bm-count").textContent = bookmarks.length ? String(bookmarks.length) : "";
    const bmGrid = $("bm-grid");
    const bmEmpty = $("bm-empty");
    bmGrid.textContent = "";
    if (!bookmarks.length) {
      bmEmpty.hidden = false;
      bmEmpty.textContent = c.bmEmpty;
    } else {
      bmEmpty.hidden = true;
      for (const b of bookmarks) {
        const a = document.createElement("a");
        a.className = "bm-item";
        a.href = b.url;
        a.appendChild(U.svgIcon("bookmark", { size: 16 }));
        const meta = document.createElement("div");
        meta.className = "bm-meta";
        const t = document.createElement("span");
        t.className = "bm-title";
        t.textContent = b.title;
        const h = document.createElement("span");
        h.className = "bm-host mono";
        h.textContent = hostOf(b.url);
        meta.appendChild(t);
        meta.appendChild(h);
        a.appendChild(meta);
        bmGrid.appendChild(a);
      }
    }

    $("trust-heading").textContent = c.trustHeading;
    const trustRow = $("nt-trust-row");
    trustRow.textContent = "";
    for (const f of c.trustFacts) {
      const box = document.createElement("div");
      box.className = "trust-fact";
      box.appendChild(U.svgIcon(f.icon, { size: 16 }));
      const span = document.createElement("span");
      span.textContent = f.text;
      box.appendChild(span);
      trustRow.appendChild(box);
    }
  }

  $("open-ledger-btn").addEventListener("click", () => U.openSidebar());

  // Addresses open directly (AEGIS checks them like any page); anything else is a Google search with SafeSearch forced on.
  $("nt-search").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = $("nt-q").value.trim();
    if (!q) return;
    const looksLikeUrl = !/\s/.test(q) && /^(https?:\/\/)?[\w-]+(\.[\w-]+)+(:\d+)?(\/.*)?$/i.test(q);
    location.href = looksLikeUrl ? (/^https?:\/\//i.test(q) ? q : `https://${q}`)
      : `https://www.google.com/search?safe=active&q=${encodeURIComponent(q)}`;
  });

  async function initData() {
    try {
      if (typeof browser !== "undefined" && browser.bookmarks && browser.bookmarks.getTree) {
        bookmarks = flattenBookmarks(await browser.bookmarks.getTree());
      }
    } catch (_) { /* ignore */ }
    try {
      const cfg = await U.runtimeSend({ type: "config.get" }).catch(() => null);
      ageBand = (cfg && cfg.age_band) || "";
      adsBlocked = Number(await U.runtimeSend({ type: "ads.count" }).catch(() => 0)) || 0;
      update = await U.runtimeSend({ type: "update.get" }).catch(() => null);
    } catch (_) { /* ignore */ }
    try {
      const st = await U.runtimeSend({ type: "pair.status" }).catch(() => null);
      if (st && st.status && st.status !== "active") {
        statusState = "unpaired";
      } else {
        const h = await U.runtimeSend({ type: "health.get" }).catch(() => null);
        statusState = h && (h.worker === "online" || h.openrouter === "enabled") ? "online" : "standby";
      }
    } catch (_) {
      statusState = "standby";
    }
    render();
  }

  U.detectLang().then((lang) => {
    currentLang = lang;
    render();
    U.initLangSwitch((next) => {
      currentLang = next;
      render();
    });
    initData();
  });
})();
