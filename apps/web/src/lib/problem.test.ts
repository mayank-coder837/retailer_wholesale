import { describe, expect, it } from "vitest";

import { initI18n, setLanguage } from "@/i18n";
import i18n from "i18next";

import { problemText, serverFieldErrors } from "@/lib/problem";

const rejected = {
  code: "validation_error",
  errors: [
    { loc: ["body", "email"], type: "value_error" },
    { loc: ["body", "addresses", 0, "city"], type: "string_too_long" },
    { loc: ["body", "credit_days"], type: "int_parsing" },
    { loc: ["body", "email"], type: "string_too_long" },
  ],
};

describe("problemText", () => {
  it("names each refused field once, with the reason, in English and Arabic", async () => {
    await initI18n();
    await setLanguage("en");
    expect(problemText(i18n.t, "parties.errors", rejected, "parties.errors.generic")).toBe(
      "Some values are missing or not valid. Check: email (not a valid email address), city (too long), credit days (not valid).",
    );
    await setLanguage("ar");
    expect(problemText(i18n.t, "parties.errors", rejected, "parties.errors.generic")).toContain(
      "البريد الإلكتروني",
    );
    await setLanguage("en");
  });

  it("is the plain message for any other error, and a fallback for an unknown code", async () => {
    await initI18n();
    await setLanguage("en");
    expect(problemText(i18n.t, "parties.errors", { code: "duplicate_party" }, "parties.errors.generic")).toBe(
      "A customer or supplier with this code or TRN already exists.",
    );
    expect(problemText(i18n.t, "parties.errors", new TypeError("x"), "parties.errors.generic")).toBe(
      "That did not work. Check the details and try again.",
    );
  });

  it("maps fields to a form's own names", () => {
    expect(serverFieldErrors(rejected, { email: "email", city: "city" })).toEqual({
      email: "email",
      city: "tooLong",
    });
  });
});
