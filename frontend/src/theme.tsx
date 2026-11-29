/** 主题模式管理：localStorage 持久化 + React 上下文。 */

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type ThemeMode = "light" | "dark";

const ThemeContext = createContext<{ mode: ThemeMode; toggle: () => void }>({
  mode: "light",
  toggle: () => {},
});

export function getThemeMode(): ThemeMode {
  return (localStorage.getItem("gm_theme") as ThemeMode) || "light";
}

export function applyThemeDom(mode: ThemeMode) {
  document.documentElement.dataset.theme = mode;
}

export function ThemeGate({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<ThemeMode>(getThemeMode);

  useEffect(() => {
    applyThemeDom(mode);
    localStorage.setItem("gm_theme", mode);
  }, [mode]);

  const value = {
    mode,
    toggle: () => setMode((m) => (m === "light" ? "dark" : "light")),
  };

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useThemeMode() {
  return useContext(ThemeContext);
}
