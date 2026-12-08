// Pairing screen: obtains one-time code from background and polls until parent confirms.
// Preserves document.title = "AEGIS pairing code: <code>" and #code / #status IDs for E2E tests.
(() => {
  "use strict";
  const U = self.AegisUI;
  const $ = (id) => document.getElementById(id);

  const COPY = {
    en: {
      kicker: "First-time setup",
      title: "Pair AEGIS with your parent",
      desc: "Ask your parent to enter this code in the AEGIS dashboard.",
      getting: "Getting a code…",
      waiting: "Waiting for your parent… (the code works for 10 minutes)",
      paired: (fam) => "Paired" + (fam ? ` with ${fam}` : "") + ". You can start browsing.",
      offline: "Can't reach AEGIS right now. Check your internet connection and try again.",
      retry: "Try again",
      noticeTitle: "How AEGIS respects your privacy",
      noticeItems: [
        { icon: "lock", text: "Only safety labels and daily counts are saved — never your URLs, searches, or page text." },
        { icon: "eye", text: "Evidence is shared only in a logged emergency, and you see the exact message in your ledger." },
        { icon: "shield", text: "You can open What My Parent Sees anytime in the sidebar and add your own note." },
      ],
      foot: "You can always review what your parent sees in the sidebar.",
      ledgerLink: "What My Parent Sees",
      startBrowsing: "Open study home",
    },
    ar: {
      kicker: "الإعداد لأول مرة",
      title: "ربط AEGIS بحساب أهلك",
      desc: "اطلب من أهلك يكتبوا الكود ده في لوحة AEGIS.",
      getting: "بنجهّز الكود…",
      waiting: "مستنيين تأكيد أهلك… (الكود شغال لمدة 10 دقايق)",
      paired: (fam) => "تم الربط" + (fam ? ` مع ${fam}` : "") + ". تقدر تبدأ التصفح دلوقتي.",
      offline: "مش قادرين نوصل لـ AEGIS دلوقتي. اتأكد من الإنترنت وجرّب تاني.",
      retry: "جرّب تاني",
      noticeTitle: "إزاي AEGIS بيحافظ على خصوصيتك",
      noticeItems: [
        { icon: "lock", text: "النظام بيحفظ تصنيفات وأرقام يومية بس — مفيش روابط أو عمليات بحث أو نص صفحات بيتبعت." },
        { icon: "eye", text: "الأدلة بتوصل فقط في الحالات الطارئة المسجلة، وبتشوف نفس الرسالة بالظبط في السجل." },
        { icon: "shield", text: "تقدر تفتح «اللي أهلك بيشوفوه» في أي وقت وتضيف ملاحظتك." },
      ],
      foot: "تقدر تشوف في أي وقت اللي أهلك بيشوفوه من الشريط الجانبي.",
      ledgerLink: "اللي أهلك بيشوفوه",
      startBrowsing: "افتح صفحة الدراسة",
    },
  };

  let currentLang = "en";
  let state = { mode: "loading", code: "…", family: "" };
  let timer = null;

  $("pair-icon").appendChild(U.svgIcon("shield", { size: 20 }));
  const startLink = $("start-browsing-link");
  if (startLink) startLink.appendChild(U.svgIcon("arrow", { size: 16, dir: true }));

  function render() {
    const c = COPY[currentLang] || COPY.en;
    U.applyLangDoc(currentLang);
    $("pair-kicker").textContent = c.kicker;
    $("pair-title").textContent = c.title;
    $("pair-desc").textContent = c.desc;
    $("notice-title").textContent = c.noticeTitle;
    $("pair-foot").textContent = c.foot;
    $("open-ledger-link").textContent = c.ledgerLink;
    const retryBtn = $("retry-btn");
    if (retryBtn) retryBtn.textContent = c.retry;
    const startText = $("start-browsing-text");
    if (startText) startText.textContent = c.startBrowsing;

    const list = $("notice-list");
    list.textContent = "";
    for (const item of c.noticeItems) {
      const li = document.createElement("li");
      li.appendChild(U.svgIcon(item.icon, { size: 16 }));
      const span = document.createElement("span");
      span.textContent = item.text;
      li.appendChild(span);
      list.appendChild(li);
    }

    const dot = $("status-dot");
    const actions = $("pair-actions");
    dot.className = "status-dot";
    if (retryBtn) retryBtn.hidden = state.mode !== "error";
    if (startLink) startLink.hidden = state.mode !== "active";
    if (state.mode === "active") {
      $("code").textContent = "✓";
      $("status").textContent = c.paired(state.family);
      dot.classList.add("status-dot--ok");
      actions.hidden = false;
    } else if (state.mode === "waiting") {
      $("code").textContent = state.code;
      $("status").textContent = c.waiting;
      actions.hidden = true;
    } else if (state.mode === "error") {
      $("code").textContent = "—";
      $("status").textContent = c.offline;
      dot.classList.add("status-dot--danger");
      actions.hidden = false;
    } else {
      $("code").textContent = "…";
      $("status").textContent = c.getting;
      actions.hidden = true;
    }
  }

  async function startPairing() {
    if (timer) {
      clearInterval(timer);
      timer = null;
    }
    state = { mode: "loading", code: "…", family: "" };
    render();
    try {
      const st = await U.runtimeSend({ type: "pair.status" }).catch(() => null);
      if (st && st.status === "active") {
        state = { mode: "active", code: "✓", family: st.family_name || "" };
        render();
        return;
      }
      const { code } = await U.runtimeSend({ type: "pair.start" });
      document.title = `AEGIS pairing code: ${code}`;
      state = { mode: "waiting", code, family: "" };
      render();
      timer = setInterval(async () => {
        const s = await U.runtimeSend({ type: "pair.status" }).catch(() => null);
        if (s && s.status === "active") {
          clearInterval(timer);
          timer = null;
          state = { mode: "active", code: "✓", family: s.family_name || "" };
          render();
        }
      }, 3000);
    } catch (_) {
      state = { mode: "error", code: "—", family: "" };
      render();
    }
  }

  $("retry-btn").addEventListener("click", startPairing);
  $("open-ledger-link").addEventListener("click", (e) => {
    if (typeof browser !== "undefined" && browser.sidebarAction && browser.sidebarAction.open) {
      e.preventDefault();
      U.openSidebar();
    }
  });

  U.detectLang().then((lang) => {
    currentLang = lang;
    render();
    U.initLangSwitch((next) => {
      currentLang = next;
      render();
    });
    startPairing();
  });
})();
