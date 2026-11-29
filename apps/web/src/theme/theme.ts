/** Light or dark. Light is the default; the choice is remembered on this device and the system setting is ignored. */
export type Theme = "light" | "dark";

export const THEME_KEY = "smartbiz.theme";

export function readTheme(): Theme {
  try {
    return localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light"; // storage blocked: light, and the choice lasts until the page is closed
  }
}

export function applyTheme(theme: Theme): void {
  document.documentElement.classList.toggle("dark", theme === "dark");
}

export function saveTheme(theme: Theme): void {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Not remembered; it still applies now.
  }
}
