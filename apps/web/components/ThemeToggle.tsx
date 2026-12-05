"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

type ThemePref = "light" | "dark";

export function ThemeToggle() {
  const [theme, setTheme] = useState<ThemePref | null>(null);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem("workloom-theme") as ThemePref | null;
      if (stored === "light" || stored === "dark") {
        apply(stored);
        setTheme(stored);
      } else {
        setTheme(window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      }
    } catch {
      setTheme("light");
    }
  }, []);

  function apply(next: ThemePref) {
    document.documentElement.setAttribute("data-theme", next);
  }

  function toggle() {
    const next: ThemePref = theme === "dark" ? "light" : "dark";
    apply(next);
    setTheme(next);
    try {
      window.localStorage.setItem("workloom-theme", next);
    } catch {
      // ignore storage failures (private browsing, etc.)
    }
  }

  return (
    <button
      onClick={toggle}
      aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
      className="rounded-lg p-2 text-[var(--text-secondary)] transition hover:bg-[var(--bg-sunken)]"
    >
      {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}
