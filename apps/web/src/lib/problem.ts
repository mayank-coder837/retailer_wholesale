import type { TFunction } from "i18next";

/**
 * Reads the field-by-field reasons out of a rejected request. The API answers a request it cannot accept with
 * `code: "validation_error"` and an `errors` list: where (`loc`, ending in the field's name) and why (`type`).
 * A form passes a map from API field names to its own keys and gets back a translation key per field, so each
 * field can say what is wrong instead of one line saying "some values are not valid".
 */
export type ProblemError = { loc: (string | number)[]; type: string; msg?: string };

/** The translation key (under `errors.`) for the kind of mistake pydantic reported. */
export function reasonKey(
  type: string,
): "required" | "tooShort" | "tooLong" | "format" | "email" | "invalid" {
  if (type === "missing") return "required";
  if (type === "string_too_short") return "tooShort";
  if (type === "string_too_long") return "tooLong";
  if (type === "string_pattern_mismatch") return "format";
  if (type === "value_error") return "email"; // the only value check a person can get wrong here is an email
  return "invalid";
}

export function serverFieldErrors<K extends string>(
  error: unknown,
  fieldOf: Record<string, K>,
): Partial<Record<K, ReturnType<typeof reasonKey>>> {
  const list = (error as { errors?: ProblemError[] } | undefined)?.errors;
  const out: Partial<Record<K, ReturnType<typeof reasonKey>>> = {};
  if (!Array.isArray(list)) return out;
  for (const e of list) {
    const key = fieldOf[String(e.loc[e.loc.length - 1])];
    if (key && !out[key]) out[key] = reasonKey(e.type);
  }
  return out;
}

/** "credit_days" as "credit days", for a field that has no translated name. */
function humanName(name: string): string {
  return name.replace(/_/g, " ");
}

/**
 * The text of a failed request for a form: the message for its error code, and for a rejected request the fields
 * that were refused and why ("Check: email (not a valid email address), phone (too long)"). `base` is the
 * namespace of that screen's error messages (e.g. "reminders.errors"), `genericKey` its fallback message.
 */
export function problemText(t: TFunction, base: string, error: unknown, genericKey: string): string {
  const raw = (error as { code?: unknown } | undefined)?.code;
  const code = typeof raw === "string" ? raw : "generic";
  const text = t(`${base}.${code}`, { defaultValue: t(genericKey) });
  const list = (error as { errors?: ProblemError[] } | undefined)?.errors;
  if (code !== "validation_error" || !Array.isArray(list)) return text;
  const seen = new Set<string>();
  const parts: string[] = [];
  for (const e of list) {
    const name = String(e.loc[e.loc.length - 1] ?? "");
    if (!name || seen.has(name)) continue;
    seen.add(name);
    parts.push(
      `${t(`problem.fields.${name}`, { defaultValue: humanName(name) })} (${t(`problem.reason.${reasonKey(e.type)}`)})`,
    );
  }
  return parts.length === 0 ? text : `${text} ${t("problem.check", { fields: parts.join(", ") })}`;
}
