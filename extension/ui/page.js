// Populates blocked, help, cant-check, and rate-limited screens from URL keys only (never blocked URLs).
(() => {
  "use strict";
  const U = self.AegisUI;
  const q = new URLSearchParams(location.search);
  const page = document.body.dataset.page;

  const COPY = {
    en: {
      titles: {
        help: "We're here for you",
        "cant-check": "Can't check this page right now",
        "rate-limited": "Slow down a little",
        blocked: "Page blocked",
      },
      kickers: {
        help: "Support & care",
        "cant-check": "Checker offline",
        "rate-limited": "Short pause",
        blocked: "AEGIS safety check",
      },
      hotlineHeading: "Talk to someone now — free and confidential",
      continueBtn: "Continue to the page",
      studyHome: "Open study home",
      ledgerLink: "What My Parent Sees",
      backBtn: "Go back",
      reassureTitle: "Known study sites still work",
      reassureItems: [
        "Egyptian Knowledge Bank (ekb.eg) and Google Classroom open directly without waiting.",
        "This screen protects you automatically whenever the AI checker cannot be reached.",
      ],
      rlTitle: "Why this pause appeared",
      rlBody: "To keep checks fast, AEGIS limits how many brand-new pages are checked in one minute. Wait a moment and try again.",
      rlWhy: {
        busy: (n) => `The safety checker is busy right now, so AEGIS is checking at most ${n} new pages a minute until it catches up.`,
        minute: (n) => `You opened more than ${n} new pages in one minute. AEGIS slows down so every page still gets checked.`,
        day: (n) => `You reached today's limit of ${n} checked pages. Study sites and pages checked before still open.`,
      },
      rlRetry: (s) => `Trying again by itself in ${s} s…`,
      rlRetrying: "Trying again…",
      rlRetryNow: "Try again now",
      footBlocked: "No URL or browsing history is stored from this check.",
      footHelp: "You can review anything shared with your parent in the AEGIS ledger.",
      footCant: "Unknown pages stay closed until the safety checker is back.",
      footRate: "Study sites and previously checked pages open right away.",
    },
    ar: {
      titles: {
        help: "إحنا هنا عشانك",
        "cant-check": "مش قادرين نفحص الصفحة دلوقتي",
        "rate-limited": "على مهلك شوية",
        blocked: "الصفحة مقفولة",
      },
      kickers: {
        help: "دعم ورعاية",
        "cant-check": "الخدمة مش متاحة حالياً",
        "rate-limited": "استراحة قصيرة",
        blocked: "فحص أمان AEGIS",
      },
      hotlineHeading: "اتكلم مع حد دلوقتي — مجاني وبسرية تامة",
      continueBtn: "كمّل للصفحة",
      studyHome: "افتح صفحة الدراسة",
      ledgerLink: "اللي أهلك بيشوفوه",
      backBtn: "ارجع للخلف",
      reassureTitle: "مواقع المذاكرة شغالة عادي",
      reassureItems: [
        "بنك المعرفة المصري (ekb.eg) و Google Classroom بيفتحوا عادي من غير انتظار.",
        "الصفحة دي بتحميك تلقائياً لو نظام الفحص مش واصل مؤقتاً.",
      ],
      rlTitle: "ليه ظهر التنبيه ده",
      rlBody: "عشان الفحص يفضل سريع، AEGIS بيحدد عدد الصفحات الجديدة في الدقيقة الواحدة. استنى شوية وجرّب تاني.",
      rlWhy: {
        busy: (n) => `نظام الفحص عليه ضغط دلوقتي، فـ AEGIS بيفحص لحد ${n} صفحة جديدة في الدقيقة لحد ما يخلّص.`,
        minute: (n) => `فتحت أكتر من ${n} صفحة جديدة في دقيقة واحدة. AEGIS بيهدّي السرعة عشان كل صفحة تتفحص.`,
        day: (n) => `وصلت لحد النهارده: ${n} صفحة متفحوصة. مواقع الدراسة والصفحات المفحوصة قبل كده لسه بتفتح.`,
      },
      rlRetry: (s) => `هنجرّب تاني لوحدنا بعد ${s} ثانية…`,
      rlRetrying: "بنجرّب تاني…",
      rlRetryNow: "جرّب دلوقتي",
      footBlocked: "ولا رابط ولا سجل تصفح بيتبعت لأهلك من الفحص ده.",
      footHelp: "تقدر تشوف أي حاجة وصلت لأهلك في سجل AEGIS.",
      footCant: "الصفحات الجديدة بتفضل مقفولة لحد ما الفحص يرجع يشتغل.",
      footRate: "مواقع الدراسة والصفحات المفحوصة قبل كده بتفتح فوراً.",
    },
  };

  const key = {
    "cant-check": "checker_unavailable",
    "rate-limited": "rate_limited",
    help: q.get("text") || "generic_block",
    blocked: AEGIS_REASON_TEXT[q.get("reason")] || "generic_block",
  }[page];
  const t = AEGIS_TEXTS[key] || AEGIS_TEXTS.generic_block;

  // Set icon once
  const iconBox = document.getElementById("page-icon");
  if (iconBox) {
    const iconName = { help: "heart", "cant-check": "wifiOff", "rate-limited": "clock", blocked: "block" }[page] || "shield";
    iconBox.appendChild(U.svgIcon(iconName, { size: 20 }));
  }

  let curLang = "en";
  function render(lang) {
    curLang = lang;
    const c = COPY[lang] || COPY.en;
    U.applyLangDoc(lang);

    document.title = `AEGIS — ${c.titles[page] || "AEGIS"}`;
    const kickerEl = document.getElementById("kicker");
    if (kickerEl) kickerEl.textContent = c.kickers[page] || "";
    document.getElementById("title").textContent = c.titles[page] || "AEGIS";

    const enEl = document.getElementById("en");
    const arEl = document.getElementById("ar");
    enEl.textContent = t.en;
    arEl.textContent = t.ar;
    enEl.hidden = lang === "ar";
    arEl.hidden = lang !== "ar";

    // Optional list_block category note
    const catNoteEl = document.getElementById("cat-note");
    const catKey = (q.get("cat") || "").toLowerCase();
    if (catNoteEl) {
      if (page === "blocked" && q.get("reason") === "list_block" && AEGIS_LIST_CATEGORY_NOTES[catKey]) {
        catNoteEl.textContent = AEGIS_LIST_CATEGORY_NOTES[catKey][lang];
        catNoteEl.hidden = false;
      } else {
        catNoteEl.hidden = true;
      }
    }

    // Reassurance / explanation panels
    const reassureTitle = document.getElementById("reassure-title");
    const reassureList = document.getElementById("reassure-list");
    if (reassureTitle && reassureList) {
      reassureTitle.textContent = c.reassureTitle;
      reassureList.textContent = "";
      for (const item of c.reassureItems) {
        const li = document.createElement("li");
        li.appendChild(U.svgIcon("check", { size: 16 }));
        const span = document.createElement("span");
        span.textContent = item;
        li.appendChild(span);
        reassureList.appendChild(li);
      }
    }
    const rlTitle = document.getElementById("rl-tip-title");
    const rlBody = document.getElementById("rl-tip-body");
    if (rlTitle && rlBody) {
      rlTitle.textContent = c.rlTitle;
      const why = q.get("why"), limit = Number(q.get("limit")) || 0;
      rlBody.textContent = limit && c.rlWhy[why] ? c.rlWhy[why](limit) : c.rlBody;
    }

    // Footers
    const footEl = document.getElementById("foot-note");
    if (footEl) {
      footEl.textContent = {
        blocked: c.footBlocked,
        help: c.footHelp,
        "cant-check": c.footCant,
        "rate-limited": c.footRate,
      }[page] || "";
    }
    const homeLink = document.getElementById("home-link");
    if (homeLink) homeLink.textContent = c.studyHome;
    const ledgerLink = document.getElementById("ledger-link");
    if (ledgerLink) ledgerLink.textContent = c.ledgerLink;

    // Hotlines (help first!)
    const hotEl = document.getElementById("hotlines");
    const helpFirstEl = document.getElementById("help-first");
    const hotHeading = document.getElementById("hotline-heading");
    if (hotHeading) hotHeading.textContent = c.hotlineHeading;
    hotEl.textContent = "";
    const nums = (q.get("hot") || "").split(",").filter((x) => /^\d{3,6}$/.test(x));
    if (helpFirstEl) helpFirstEl.hidden = nums.length === 0;
    for (const n of nums) {
      const a = document.createElement("a");
      a.className = "hotline-btn";
      a.href = "tel:" + n;

      const meta = document.createElement("span");
      meta.className = "hotline-meta";
      const numSpan = document.createElement("span");
      numSpan.className = "hotline-num";
      numSpan.textContent = n;
      const subSpan = document.createElement("span");
      subSpan.className = "hotline-sub";
      subSpan.textContent = (AEGIS_HOTLINE_LABELS[n] && AEGIS_HOTLINE_LABELS[n][lang]) || (lang === "ar" ? "خط مساعدة مجاني" : "Free helpline");
      meta.appendChild(numSpan);
      meta.appendChild(subSpan);

      a.appendChild(meta);
      a.appendChild(U.svgIcon("phone", { size: 18 }));
      hotEl.appendChild(a);
    }

    // Links + actions
    const linksEl = document.getElementById("links");
    linksEl.textContent = "";
    if (page === "help" && q.get("cont") === "1") {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn btn-secondary";
      b.textContent = c.continueBtn;
      b.appendChild(U.svgIcon("arrow", { size: 16, dir: true }));
      b.addEventListener("click", () => {
        U.runtimeSend({ type: "help.continue" }).catch(() => {});
      });
      linksEl.appendChild(b);
    }

    if (page === "blocked" || page === "help") {
      const linkList = AEGIS_LINKS[q.get("links")] || AEGIS_LINKS.generic;
      for (const l of linkList) {
        if (page === "help" && nums.length && l.url.startsWith("tel:")) continue;
        const a = document.createElement("a");
        a.className = "btn btn-primary";
        a.href = l.url;
        const txt = document.createElement("span");
        txt.textContent = lang === "ar" && l.titleAr ? l.titleAr : l.title;
        a.appendChild(txt);
        a.appendChild(U.svgIcon(l.url.startsWith("tel:") ? "phone" : "external", { size: 16 }));
        linksEl.appendChild(a);
      }
    }

    if (page === "cant-check" || page === "rate-limited") {
      const homeBtn = document.createElement("a");
      homeBtn.className = "btn btn-primary";
      homeBtn.href = "newtab.html";
      homeBtn.textContent = c.studyHome;
      homeBtn.appendChild(U.svgIcon("book", { size: 16 }));
      linksEl.appendChild(homeBtn);

      if (history.length > 1) {
        const back = document.createElement("button");
        back.type = "button";
        back.className = "btn btn-secondary";
        back.textContent = c.backBtn;
        back.addEventListener("click", () => history.back());
        linksEl.appendChild(back);
      }
    }
  }

  const ledgerLinkEl = document.getElementById("ledger-link");
  if (ledgerLinkEl) {
    ledgerLinkEl.addEventListener("click", (e) => {
      if (typeof browser !== "undefined" && browser.sidebarAction && browser.sidebarAction.open) {
        e.preventDefault();
        U.openSidebar();
      }
    });
  }

  // Automatic recovery: count down the server's wait, then open the page again (not for the daily limit).
  function startRetry() {
    const el = document.getElementById("rl-retry");
    const btn = document.getElementById("rl-retry-now");
    if (page !== "rate-limited" || !el || q.get("why") === "day") return;
    let left = Math.max(3, Math.min(Number(q.get("wait")) || 10, 90));
    const retry = () => {
      clearInterval(timer);
      el.textContent = (COPY[curLang] || COPY.en).rlRetrying;
      btn.hidden = true;
      U.runtimeSend({ type: "paused.retry" }).catch(() => {});
    };
    const tick = () => {
      const c = COPY[curLang] || COPY.en;
      btn.textContent = c.rlRetryNow;
      if (left <= 0) return retry();
      el.textContent = c.rlRetry(left);
      left -= 1;
    };
    btn.hidden = false;
    btn.addEventListener("click", retry);
    const timer = setInterval(tick, 1000);
    tick();
  }

  U.detectLang().then((lang) => {
    render(lang);
    U.initLangSwitch((next) => render(next));
    startRetry();
  });
})();
