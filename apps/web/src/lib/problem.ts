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
