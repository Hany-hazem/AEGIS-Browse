// "Ask AEGIS" panel in the sidebar. The background makes the network call (POST /v1/ask);
// answers are shown with textContent only, never as HTML (docs/team.md rule 2).
(() => {
  "use strict";
  const U = self.AegisUI;
  const $ = (id) => document.getElementById(id);

  const COPY = {
    en: {
      title: "Ask AEGIS",
      placeholder: "Is this link safe? What is phishing? Someone is bothering me online…",
      withPage: "About the page I'm on",
      ask: "Ask",
      thinking: "Thinking…",
      hotlines: "Free help lines:",
      errors: {
        rate_limited: "That's a lot of questions! Take a short break and try again in a minute.",
        unavailable: "Ask AEGIS can't answer right now. Try again in a little while.",
        offline: "Can't reach AEGIS. Check your internet connection.",
        not_paired: "AEGIS isn't paired with a parent account yet.",
        empty: "Type a question first.",
      },
    },
    ar: {
      title: "اسأل AEGIS",
      placeholder: "اللينك ده آمن؟ يعني إيه تصيّد؟ في حد بيضايقني على النت…",
      withPage: "عن الصفحة اللي أنا فيها",
      ask: "اسأل",
      thinking: "بفكّر…",
      hotlines: "أرقام مساعدة مجانية:",
      errors: {
        rate_limited: "أسئلة كتير أوي! خد استراحة صغيرة وجرّب تاني كمان دقيقة.",
        unavailable: "اسأل AEGIS مش قادر يرد دلوقتي. جرّب تاني كمان شوية.",
        offline: "مش قادرين نوصل لـ AEGIS. اتأكد من الإنترنت.",
        not_paired: "AEGIS لسه مش مربوط بحساب ولي الأمر.",
        empty: "اكتب سؤالك الأول.",
      },
    },
  };
  const lang = () => (document.documentElement.lang === "ar" ? "ar" : "en");
  const c = () => COPY[lang()];
  let last = null;  // last result, re-rendered when the language changes

  function paintLabels() {
    $("ask-title").textContent = c().title;
    $("ask-input").placeholder = c().placeholder;
    $("ask-input").setAttribute("aria-label", c().title);
    $("ask-page-label").textContent = c().withPage;
    $("ask-submit").textContent = c().ask;
    if (last) show(last);
  }

  function show(res) {
    last = res;
    const out = $("ask-out");
    out.hidden = false;
    out.textContent = "";
    out.className = "ask-out" + (res.error ? " ask-out--error" : res.kind === "help" ? " ask-out--help" : "");
    const p = document.createElement("p");
    p.dir = "auto";
    p.textContent = res.pending ? c().thinking : res.error ? (c().errors[res.error] || c().errors.unavailable) : String(res.text || "");
    out.appendChild(p);
    if (Array.isArray(res.hotlines) && res.hotlines.length) {
      const h = document.createElement("p");
      h.className = "ask-hotlines";
      h.textContent = `${c().hotlines} ${res.hotlines.map(String).join(" · ")}`;
      out.appendChild(h);
    }
  }

  $("ask-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = $("ask-input").value.trim();
    if (!q) return show({ error: "empty" });
    $("ask-submit").disabled = true;
    show({ pending: true });
    try {
      show((await U.runtimeSend({ type: "ask", question: q, with_page: $("ask-page").checked })) || { error: "unavailable" });
    } catch (_) {
      show({ error: "offline" });
    } finally {
      $("ask-submit").disabled = false;
    }
  });
  $("ask-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("ask-form").requestSubmit(); }
  });

  // sidebar.js owns the language switch; follow it
  new MutationObserver(paintLabels).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  paintLabels();
})();
