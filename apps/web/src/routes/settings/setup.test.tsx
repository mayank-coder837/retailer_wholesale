import { render, screen, within } from "@testing-library/react";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

describe("Setup", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/settings";
  });

  it("lists every setup screen in groups, each one a link", async () => {
    const { api } = shopApi({ signedIn: true } as Parameters<typeof shopApi>[0]);
    render(<App api={api} />);

    const pos = await screen.findByRole("region", { name: "Point of sale" });
    expect(within(pos).getByRole("link", { name: "Tills" }).getAttribute("href")).toMatch(/\/till$/);
    const buying = screen.getByRole("region", { name: "Buying" });
    expect(within(buying).getByRole("link", { name: "Reorder levels" }).getAttribute("href")).toMatch(
      /\/reorder$/,
    );
    const people = screen.getByRole("region", { name: "People" });
    expect(within(people).getByRole("link", { name: "Payroll and bank file" }).getAttribute("href")).toMatch(
      /\/payroll$/,
    );
    // A desktop-only page is not offered in the browser.
    expect(screen.queryByRole("link", { name: "This PC" })).toBeNull();
  });

  it("works in Arabic", async () => {
    await setLanguage("ar");
    const { api } = shopApi({ signedIn: true } as Parameters<typeof shopApi>[0]);
    render(<App api={api} />);
    expect(await screen.findByRole("heading", { name: "الإعدادات" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "نقطة البيع" })).toBeInTheDocument();
  });
});
