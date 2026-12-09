// "What My Parent Sees" ledger sidebar (brief_task3.md §5).
// Strictly uses textContent / DOM construction (never innerHTML) for all server/entry data, and provides no delete action.
(() => {
  "use strict";
  const U = self.AegisUI;
  const $ = (id) => document.getElementById(id);

  const COPY = {
    en: {
      title: "What My Parent Sees",
      sub: "You and your parent see the exact same words. You can add a note to any entry.",
      refresh: "Refresh ledger",
      loading: "Loading ledger…",
      empty: "Nothing has been shared with your parent yet. Weekly summaries and alerts will appear here.",
      offline: "Can't load the ledger right now. Check that AEGIS is paired and online.",
      previewBtn: "Load sample preview",
      sent: "Sent",
      pendingAt: (t) => `Will be sent at ${t}`,
      periodLabel: (p) => (p ? `${({ day: "Day", week: "Week", month: "Month", year: "Year" })[p.kind] || p.kind}: ${p.from} to ${p.to}` : ""),
      tipLabel: "Parenting tip",
      tipSource: (s) => `Source: ${s}`,
      evidenceLabel: "Shared in this emergency release",
      alertLabel: "Safety alert",
      categoryLabel: "Category",
      evidenceStatusLabel: "Evidence",
      sharedLabel: "What was shared",
      sharedItems: {
        "web address": "Web address (domain & masked path)",
        "short page text": "Short page text excerpt",
        "search words": "The search words",
      },
      devicePaired: "Device paired with parent account",
      settingsUpdated: "Updated settings",
      yourNotes: "Your notes",
      notePlaceholder: "Add context for your parent (max 280 chars)",
      addNote: "Add note",
      sending: "Saving…",
      kinds: {
        digest: "Summary digest",
        alert: "Emergency alert",
        breakglass_release: "Emergency evidence shared",
        manual_unlock: "Parent unlocked entry",
        settings_change: "Settings updated",
      },
      areas: {
        online_safety: "Online safety",
        reported_counts: "Reported counts",
        study_leisure: "Study & leisure",
        sleep_late_night: "Late-night activity",
        screen_time: "Screen time",
        values_layer: "Family values",
        severe_pattern: "Repeated safety risk",
        harmful_content: "Harmful topics blocked",
      },
    },
    ar: {
      title: "اللي أهلك بيشوفوه",
      sub: "إنت وأهلك بتشوفوا نفس الكلام بالظبط. تقدر تضيف ملاحظة لأي بند.",
      refresh: "تحديث السجل",
      loading: "بنحمّل السجل…",
      empty: "مفيش أي تقارير اتبعتت لأهلك لحد دلوقتي. الملخصات والتنبيهات هتظهر هنا.",
      offline: "مش قادرين نحمّل السجل دلوقتي. اتأكد إن AEGIS مربوط ومتصل بالإنترنت.",
      previewBtn: "عرض مثال تجريبي",
      sent: "اتبعت",
      pendingAt: (t) => `هيتبعت الساعة ${t}`,
      periodLabel: (p) => (p ? `${({ day: "يوم", week: "أسبوع", month: "شهر", year: "سنة" })[p.kind] || p.kind}: ${p.from} ← ${p.to}` : ""),
      tipLabel: "نصيحة للوالدين",
      tipSource: (s) => `المصدر: ${s}`,
      evidenceLabel: "اللي اتبعت في الحالة الطارئة دي",
      alertLabel: "تنبيه أمان",
      categoryLabel: "التصنيف",
      evidenceStatusLabel: "الدليل",
      sharedLabel: "اللي تم مشاركته",
      sharedItems: {
        "web address": "عنوان الموقع (النطاق والمسار المموه)",
        "short page text": "مقتطف قصير من نص الصفحة",
        "search words": "الكلام اللي اتبحث عنه",
      },
      devicePaired: "تم ربط الجهاز بحساب ولي الأمر",
      settingsUpdated: "الإعدادات المعدلة",
      yourNotes: "ملاحظاتك",
      notePlaceholder: "اكتب توضيح لأهلك (بحد أقصى 280 حرف)",
      addNote: "إضافة ملاحظة",
      sending: "بيتحفظ…",
      kinds: {
        digest: "ملخص دوري",
        alert: "تنبيه طارئ",
        breakglass_release: "مشاركة دليل في حالة طارئة",
        manual_unlock: "فتح يدوي من ولي الأمر",
        settings_change: "تعديل الإعدادات",
      },
      areas: {
        online_safety: "الأمان على الإنترنت",
        reported_counts: "الأرقام المسجلة",
        study_leisure: "الدراسة والترفيه",
        sleep_late_night: "الاستخدام المتأخر ليلاً",
        screen_time: "وقت الشاشة",
        values_layer: "قيم العيلة",
        severe_pattern: "نمط خطر متكرر",
        harmful_content: "مواضيع مؤذية اتقفلت",
      },
    },
  };

  // Server-written text in the sidebar's language: titles rebuilt from the entry kind (old entries too); new digests
  // and alerts carry both languages (`translations`, `summary_i18n`). Same rules as the dashboard (serverText.js).
  Object.assign(COPY.en, {
    serverLang: "en",
    titles: {
      digest: (p) => `${({ day: "Daily", week: "Weekly", month: "Monthly", year: "Yearly" })[p.kind] || p.kind} digest · ${p.from}`,
      alertBreakglass: "Safety alert (break-glass)", alertPattern: "Safety alert (pattern over several days)",
      release: "Evidence released to your parent for a safety alert", paired: "Device paired with a parent account",
      settings: "Settings updated",
    },
    cats: { scam: "Scams", phishing: "Phishing", self_harm: "Self-harm", sexual_exploitation: "Exploitation",
            cyberbullying: "Bullying", violence: "Violence" },
    evidenceNone: "None: a pattern from daily counts", evidenceRequested: "Requested from this browser",
    settingNames: { age_band: "age band", language: "language", digest_periods: "digest schedule",
                    allowlist_domains: "allowed sites", values_strictness: "family values",
                    extra_blocked_categories: "extra blocked categories", manual_unlock: "manual unlock",
                    agent_data_level: "data level" },
  });
  Object.assign(COPY.ar, {
    serverLang: "ar-EG",
    titles: {
      digest: (p) => `ملخص ${({ day: "يومي", week: "أسبوعي", month: "شهري", year: "سنوي" })[p.kind] || p.kind} · ${p.from}`,
      alertBreakglass: "تنبيه أمان (طوارئ)", alertPattern: "تنبيه أمان (نمط اتكرر كام يوم)",
      release: "اتشارك مع أهلك دليل لتنبيه أمان", paired: "الجهاز اتربط بحساب ولي الأمر",
      settings: "الإعدادات اتغيرت",
    },
    cats: { scam: "نصب", phishing: "تصيّد", self_harm: "إيذاء النفس", sexual_exploitation: "استغلال",
            cyberbullying: "تنمّر", violence: "عنف" },
    evidenceNone: "مفيش: نمط من العدّ اليومي", evidenceRequested: "اتطلب من المتصفح ده",
    settingNames: { age_band: "الفئة العمرية", language: "اللغة", digest_periods: "دورية الملخص",
                    allowlist_domains: "المواقع المسموحة", values_strictness: "قيم العيلة",
                    extra_blocked_categories: "فئات مقفولة زيادة", manual_unlock: "الفتح اليدوي",
                    agent_data_level: "مستوى البيانات" },
  });

  function entryTitle(entry, c) {
    const p = entry.payload || {};
    if (entry.kind === "digest" && p.period) return c.titles.digest(p.period);
    if (entry.kind === "alert") return String(p.evidence || "").startsWith("none") ? c.titles.alertPattern : c.titles.alertBreakglass;
    if (entry.kind === "breakglass_release") return c.titles.release;
    if (entry.kind === "settings_change") return p.event === "device_paired" ? c.titles.paired : c.titles.settings;
    return String(entry.reason || "");
  }

  const SAMPLE_ENTRIES = [
    {
      entry_id: "0577bdad-6f1a-45aa-a4fa-178c9ecd24ee",
      ts: "2026-12-05T17:44:28.169928Z",
      kind: "digest",
      status: "pending_send",
      send_at: "2026-12-05T18:14:28.169928Z",
      reason: "Week digest 2026-11-30",
      payload: {
        period: { kind: "week", from: "2026-11-30", to: "2026-12-06" },
        areas: [
          { area: "online_safety", status: "green", change: "pages blocked: 1 scam or phishing, 0 malware" },
          { area: "reported_counts", status: "green", change: "news or politics pages opened (counted, not blocked): 2" },
        ],
        sentences: [
          "Here is a calm summary of this period, compared with the teen's own usual weeks.",
          "Things look steady overall, with nothing that needs your attention.",
        ],
        tip: { text: "Keep it a conversation, not an inspection; ask open questions about their week." },
        translations: {
          "ar-EG": {
            sentences: ["ده ملخص هادي للفترة دي، مقارنةً بالأسابيع المعتادة لابنك أو بنتك.",
                        "الأمور ماشية كويس عموماً، ومفيش حاجة محتاجة قلق."],
            changes: ["صفحات اتقفلت: 1 نصب أو تصيّد، 0 برامج ضارة",
                      "صفحات أخبار أو سياسة اتفتحت (بنعدّها بس، مش بنقفلها): 2"],
            tip_text: "خليها دردشة مش تفتيش؛ اسأل أسئلة مفتوحة عن أسبوعهم.",
          },
        },
      },
      teen_notes: [],
    },
  ];

  let currentLang = "en";
  let currentEntries = null;
  let loadError = false;
  let isDemo = new URLSearchParams(location.search).get("demo") === "1";

  $("refresh-btn").appendChild(U.svgIcon("refresh", { size: 16 }));

  function textEl(tag, cls, text, dir) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (dir) node.dir = dir;
    node.textContent = text;
    return node;
  }

  function renderPayload(entry, c) {
    const frag = document.createDocumentFragment();
    const p = entry.payload || {};

    if (entry.kind === "digest") {
      const tr = (p.translations && p.translations[c.serverLang]) || {};
      if (p.period) frag.appendChild(textEl("p", "entry-time", c.periodLabel(p.period)));
      if (Array.isArray(p.areas) && p.areas.length) {
        const ul = document.createElement("ul");
        ul.className = "digest-areas";
        p.areas.forEach((a, i) => {
          const li = document.createElement("li");
          li.className = "digest-area";
          const dot = document.createElement("span");
          dot.className = `area-dot area-dot--${String(a.status || "green").toLowerCase()}`;
          const body = document.createElement("div");
          body.appendChild(textEl("span", "area-name", c.areas[a.area] || String(a.area || "")));
          body.appendChild(textEl("span", "area-change", String((tr.changes && tr.changes[i]) || a.change || ""), "auto"));
          li.appendChild(dot);
          li.appendChild(body);
          ul.appendChild(li);
        });
        frag.appendChild(ul);
      }
      const sentences = Array.isArray(tr.sentences) ? tr.sentences : p.sentences;
      if (Array.isArray(sentences) && sentences.length) {
        const ul = document.createElement("ul");
        ul.className = "entry-sentences";
        for (const s of sentences) {
          ul.appendChild(textEl("li", "", String(s), "auto"));
        }
        frag.appendChild(ul);
      }
      if (p.tip && p.tip.text) {
        const box = document.createElement("div");
        box.className = "tip-box";
        box.appendChild(textEl("span", "tip-label", c.tipLabel));
        box.appendChild(textEl("span", "", String(tr.tip_text || p.tip.text), "auto"));
        if (p.tip.source) {
          box.appendChild(textEl("span", "tip-source", c.tipSource(String(p.tip.source)), "auto"));
        }
        frag.appendChild(box);
      }
      return frag;
    }

    if (entry.kind === "breakglass_release") {
      const box = document.createElement("div");
      box.className = "evidence-box";
      box.appendChild(textEl("span", "tip-label", c.evidenceLabel));
      if (p.category) {
        box.appendChild(textEl("span", "", `${c.categoryLabel}: ${c.cats[p.category] || String(p.category)}`, "auto"));
      }
      if (Array.isArray(p.shared) && p.shared.length) {
        box.appendChild(textEl("span", "evidence-sub", c.sharedLabel));
        const ul = document.createElement("ul");
        ul.className = "evidence-list";
        for (const item of p.shared) {
          const key = String(item);
          ul.appendChild(textEl("li", "", (c.sharedItems && c.sharedItems[key]) || key, "auto"));
        }
        box.appendChild(ul);
      }
      if (p.url) box.appendChild(textEl("span", "evidence-url", String(p.url)));
      if (p.snippet) box.appendChild(textEl("span", "", String(p.snippet), "auto"));
      frag.appendChild(box);
      return frag;
    }

    if (entry.kind === "alert") {
      const box = document.createElement("div");
      box.className = "evidence-box";
      box.appendChild(textEl("span", "tip-label", c.alertLabel));
      const summary = (p.summary_i18n && p.summary_i18n[c.serverLang]) || p.summary
        || (p.summary_key ? String(p.summary_key).replace(/[._]/g, " ") : "");
      if (summary) box.appendChild(textEl("span", "alert-summary", String(summary), "auto"));
      if (p.category) box.appendChild(textEl("span", "", `${c.categoryLabel}: ${c.cats[p.category] || String(p.category)}`, "auto"));
      if (p.evidence) {
        const ev = String(p.evidence).startsWith("none") ? c.evidenceNone : c.evidenceRequested;
        box.appendChild(textEl("span", "", `${c.evidenceStatusLabel}: ${ev}`, "auto"));
      }
      frag.appendChild(box);
      return frag;
    }

    if (entry.kind === "settings_change") {
      const kv = document.createElement("div");
      kv.className = "kv-list";
      if (p.event === "device_paired") {
        kv.appendChild(textEl("span", "", c.devicePaired));
      } else if (Array.isArray(p.changed) && p.changed.length) {
        const names = p.changed.map((k) => c.settingNames[k] || String(k)).join(c.serverLang === "ar-EG" ? "، " : ", ");
        kv.appendChild(textEl("span", "", `${c.settingsUpdated}: ${names}`, "auto"));
      }
      if (kv.childNodes.length) {
        frag.appendChild(kv);
        return frag;
      }
    }

    if (p.url || p.snippet) {
      const box = document.createElement("div");
      box.className = "evidence-box";
      box.appendChild(textEl("span", "tip-label", c.evidenceLabel));
      if (p.url) box.appendChild(textEl("span", "evidence-url", String(p.url)));
      if (p.snippet) box.appendChild(textEl("span", "", String(p.snippet), "auto"));
      frag.appendChild(box);
      return frag;
    }

    const kv = document.createElement("div");
    kv.className = "kv-list";
    for (const [k, v] of Object.entries(p)) {
      if (v === null || v === undefined || v === "" || Array.isArray(v) && !v.length) continue;
      const line = document.createElement("span");
      line.textContent = `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`;
      kv.appendChild(line);
    }
    if (kv.childNodes.length) frag.appendChild(kv);
    return frag;
  }

  function renderEntry(entry, c) {
    const card = document.createElement("article");
    card.className = "entry";

    const top = document.createElement("div");
    top.className = "entry-top";
    top.appendChild(textEl("span", "entry-kind", c.kinds[entry.kind] || String(entry.kind)));

    const isPending = entry.status === "pending_send";
    const statusText = isPending ? c.pendingAt(U.formatTs(entry.send_at, currentLang)) : c.sent;
    const statusBadge = textEl("span", `entry-status ${isPending ? "entry-status--pending" : ""}`, statusText);
    top.appendChild(statusBadge);
    card.appendChild(top);

    const head = document.createElement("div");
    head.appendChild(textEl("h2", "entry-reason", entryTitle(entry, c), "auto"));
    head.appendChild(textEl("p", "entry-time", U.formatTs(entry.ts, currentLang)));
    card.appendChild(head);

    card.appendChild(renderPayload(entry, c));

    // Teen notes (no delete button anywhere, per brief_task3.md §3 [DECIDED])
    const notesBlock = document.createElement("div");
    notesBlock.className = "notes-block";
    if (Array.isArray(entry.teen_notes) && entry.teen_notes.length) {
      notesBlock.appendChild(textEl("span", "entry-time", c.yourNotes));
      const ul = document.createElement("ul");
      ul.className = "notes-list";
      for (const n of entry.teen_notes) {
        const li = document.createElement("li");
        li.className = "note-item";
        li.appendChild(textEl("span", "note-meta", U.formatTs(n.ts, currentLang)));
        const bdi = document.createElement("bdi");
        bdi.textContent = String(n.text || "");
        li.appendChild(bdi);
        ul.appendChild(li);
      }
      notesBlock.appendChild(ul);
    }

    const form = document.createElement("form");
    form.className = "note-form";
    const ta = document.createElement("textarea");
    ta.className = "note-input";
    ta.maxLength = 280;
    ta.rows = 2;
    ta.placeholder = c.notePlaceholder;
    ta.setAttribute("aria-label", c.notePlaceholder);

    const actions = document.createElement("div");
    actions.className = "note-actions";
    const counter = textEl("span", "note-count mono", "0/280");
    const submit = document.createElement("button");
    submit.type = "submit";
    submit.className = "btn btn-primary note-submit";
    submit.textContent = c.addNote;

    ta.addEventListener("input", () => {
      counter.textContent = `${ta.value.length}/280`;
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = ta.value.trim();
      if (!text) return;
      submit.disabled = true;
      submit.textContent = c.sending;
      try {
        if (isDemo) {
          entry.teen_notes = entry.teen_notes || [];
          entry.teen_notes.push({ ts: new Date().toISOString(), text });
          render();
          return;
        }
        await U.runtimeSend({ type: "ledger.note", entry_id: entry.entry_id, text });
        ta.value = "";
        await loadLedger();
      } catch (_) {
        submit.disabled = false;
        submit.textContent = c.addNote;
      }
    });

    actions.appendChild(counter);
    actions.appendChild(submit);
    form.appendChild(ta);
    form.appendChild(actions);
    notesBlock.appendChild(form);
    card.appendChild(notesBlock);

    return card;
  }

  function render() {
    const c = COPY[currentLang] || COPY.en;
    U.applyLangDoc(currentLang);
    document.title = `AEGIS — ${c.title}`;
    $("sb-title").textContent = c.title;
    $("sb-sub").textContent = c.sub;
    $("refresh-btn").setAttribute("aria-label", c.refresh);
    $("refresh-btn").title = c.refresh;

    const stateEl = $("sb-state");
    const listEl = $("entries");
    listEl.textContent = "";

    if (loadError) {
      stateEl.hidden = false;
      stateEl.textContent = "";
      stateEl.appendChild(textEl("p", "", c.offline));
      if (typeof browser === "undefined" || !browser.runtime) {
        const preview = document.createElement("button");
        preview.type = "button";
        preview.className = "btn btn-secondary note-submit";
        preview.textContent = c.previewBtn;
        preview.addEventListener("click", () => {
          isDemo = true;
          loadError = false;
          currentEntries = JSON.parse(JSON.stringify(SAMPLE_ENTRIES));
          render();
        });
        stateEl.appendChild(preview);
      }
      return;
    }

    if (currentEntries === null) {
      stateEl.hidden = false;
      stateEl.textContent = c.loading;
      return;
    }

    if (!currentEntries.length) {
      stateEl.hidden = false;
      stateEl.textContent = c.empty;
      return;
    }

    stateEl.hidden = true;
    for (const entry of currentEntries) {
      listEl.appendChild(renderEntry(entry, c));
    }
  }

  async function loadLedger() {
    loadError = false;
    if (isDemo) {
      currentEntries = JSON.parse(JSON.stringify(SAMPLE_ENTRIES));
      render();
      return;
    }
    currentEntries = null;
    render();
    try {
      const res = await U.runtimeSend({ type: "ledger.get" });
      currentEntries = (res && Array.isArray(res.entries)) ? res.entries : [];
    } catch (_) {
      loadError = true;
    }
    render();
  }

  $("refresh-btn").addEventListener("click", loadLedger);

  U.detectLang().then((lang) => {
    currentLang = lang;
    U.initLangSwitch((next) => {
      currentLang = next;
      render();
    });
    loadLedger();
  });
})();
