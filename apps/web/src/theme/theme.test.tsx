import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";

import { initI18n, setLanguage } from "@/i18n";
import { applyTheme, readTheme, THEME_KEY } from "@/theme/theme";
import { ThemeToggle } from "@/theme/theme-toggle";

describe("light by default, dark by choice", () => {
  beforeAll(async () => {
    await initI18n();
    await setLanguage("en");
  });
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove("dark");
  });
  afterEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove("dark");
  });

  it("is light when nothing was chosen, whatever the system prefers", () => {
    // Even if the operating system asks for dark, nothing was chosen here, so the app stays light.
    window.matchMedia = ((query: string) => ({
      matches: query.includes("dark"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    })) as unknown as typeof window.matchMedia;
    expect(readTheme()).toBe("light");
    applyTheme(readTheme());
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("switches to dark with the toggle, remembers it, and switches back", async () => {
    render(<ThemeToggle />);
    const toggle = screen.getByRole("button", { name: "Switch to dark mode" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");

    await userEvent.click(toggle);
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
    expect(screen.getByRole("button", { name: "Switch to light mode" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    await userEvent.click(screen.getByRole("button", { name: "Switch to light mode" }));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });

  it("starts dark only for someone who chose dark before", () => {
    localStorage.setItem(THEME_KEY, "dark");
    expect(readTheme()).toBe("dark");
    render(<ThemeToggle />);
    expect(screen.getByRole("button", { name: "Switch to light mode" })).toBeInTheDocument();
  });
});
