import { useCallback, useEffect, useState } from "react";
import { translate } from "./translations";

const LANG_KEY = "aegis_dashboard_lang";

export function applyDocumentDirection(lang) {
  const isAr = lang === "ar-EG";
  document.documentElement.lang = isAr ? "ar-EG" : "en";
  document.documentElement.dir = isAr ? "rtl" : "ltr";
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
