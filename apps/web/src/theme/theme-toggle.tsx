import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { applyTheme, readTheme, saveTheme, type Theme } from "@/theme/theme";

function Icon({ theme }: { theme: Theme }) {
  // The icon shows what a press will switch to: a moon in light mode, a sun in dark mode.
  return (
    <svg
      viewBox="0 0 24 24"
      width="1.1em"
      height="1.1em"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      aria-hidden
    >
      {theme === "light" ? (
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" strokeLinejoin="round" />
      ) : (
        <>
          <circle cx="12" cy="12" r="4" />
          <path
            d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
            strokeLinecap="round"
          />
        </>
      )}
    </svg>
  );
}

export function ThemeToggle() {
  const { t } = useTranslation();
  const [theme, setTheme] = useState<Theme>(() => readTheme());

  function toggle() {
    const next: Theme = theme === "light" ? "dark" : "light";
    applyTheme(next);
    saveTheme(next);
    setTheme(next);
  }

  return (
    <Button
      variant="outline"
      size="sm"
      className="w-8 px-0"
      aria-pressed={theme === "dark"}
      aria-label={t(theme === "light" ? "theme.toDark" : "theme.toLight")}
      title={t(theme === "light" ? "theme.toDark" : "theme.toLight")}
      onClick={toggle}
    >
      <Icon theme={theme} />
    </Button>
  );
}
