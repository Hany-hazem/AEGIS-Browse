import { useCallback, useEffect, useState } from "react";

const THEME_KEY = "aegis_dashboard_theme";

// Light or dark: the choice made this session (sessionStorage, like the language), else the system setting.
export function useTheme() {
  const [theme, setTheme] = useState(() => {
    try {
      const saved = sessionStorage.getItem(THEME_KEY);
      if (saved === "light" || saved === "dark") return saved;
    } catch {
      // storage blocked: fall through to the system setting
    }
    return typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((cur) => {
      const next = cur === "dark" ? "light" : "dark";
      try {
        sessionStorage.setItem(THEME_KEY, next);
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  return { theme, toggleTheme };
}
