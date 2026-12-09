// Text the server wrote, shown in the dashboard's language. New entries carry both languages
// (digest `translations`, alert `summary_i18n`); titles are rebuilt from the entry kind, so old entries translate too.

export function entryTitle(entry, t) {
  const p = entry.payload || {};
  if (entry.kind === "digest" && p.period) {
    return t("ledgerTitle_digest", { period: t(`periodOpt_${p.period.kind}`), date: p.period.from });
  }
  if (entry.kind === "alert") {
    return String(p.evidence || "").startsWith("none") ? t("ledgerTitle_alertPattern") : t("ledgerTitle_alertBreakglass");
  }
  if (entry.kind === "breakglass_release") return t("ledgerTitle_release");
  if (entry.kind === "settings_change") {
    return p.event === "device_paired" ? t("ledgerTitle_paired") : t("ledgerTitle_settings");
  }
  return entry.reason || "";
}

// Digest text in `lang`; falls back to the stored language for digests made before translations existed.
export function digestText(d, lang) {
  const tr = d?.translations?.[lang];
  const areas = Array.isArray(d?.areas) ? d.areas : [];
  return {
    sentences: tr?.sentences || d?.sentences || [],
    changes: areas.map((a, i) => tr?.changes?.[i] ?? a.change),
    tipText: tr?.tip_text || d?.tip?.text || "",
  };
}

export function alertSummary(p, lang) {
  return p?.summary_i18n?.[lang] || p?.summary || "";
}

export function settingsChanged(p, t) {
  if (!Array.isArray(p?.changed)) return p?.event === "device_paired" ? t("ledgerTitle_paired") : "";
  return p.changed.map((k) => {
    const label = t(`setting_${k}`);
    return label === `setting_${k}` ? k : label;
  }).join(document.documentElement.lang === "ar-EG" ? "، " : ", ");
}

export function categoryName(cat, t) {
  const label = t(`cat_${cat}`);
  return label === `cat_${cat}` ? cat : label;
}
