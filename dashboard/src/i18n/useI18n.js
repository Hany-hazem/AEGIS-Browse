import { useCallback, useEffect, useState } from "react";
import { translate } from "./translations";

const LANG_KEY = "aegis_dashboard_lang";

export function applyDocumentDirection(lang) {
  const isAr = lang === "ar-EG";
  document.documentElement.lang = isAr ? "ar-EG" : "en";
  document.documentElement.dir = isAr ? "rtl" : "ltr";
}

// Same format as the browser sidebar (extension/ui/ui-core.js formatTs), so both ledgers read alike.
export function formatTs(iso, opts = { dateStyle: "medium", timeStyle: "short" }) {
  if (!iso) return "";
  // date-only "YYYY-MM-DD" would parse as UTC midnight and shift a day west of UTC; read it as local noon
  const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(iso) ? `${iso}T12:00:00` : iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  const isAr = document.documentElement.lang === "ar-EG";
  return new Intl.DateTimeFormat(isAr ? "ar-EG" : "en-GB", { ...opts, numberingSystem: "latn" }).format(d);
}

export function useI18n(initial = "en") {
  const [lang, setLangState] = useState(() => {
    try {
      const saved = sessionStorage.getItem(LANG_KEY);
      if (saved === "en" || saved === "ar-EG") return saved;
    } catch {
      // ignore storage errors in tests
    }
    return initial;
  });

  useEffect(() => {
    applyDocumentDirection(lang);
    try {
      sessionStorage.setItem(LANG_KEY, lang);
    } catch {
      // ignore
    }
  }, [lang]);

  const setLang = useCallback((next) => {
    setLangState(next === "ar-EG" ? "ar-EG" : "en");
  }, []);

  const t = useCallback((key, vars) => translate(lang, key, vars), [lang]);

  return { lang, setLang, t, isRtl: lang === "ar-EG" };
}
