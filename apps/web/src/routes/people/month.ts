/** A month as a name in the screen's language: "December 2026". */
export function monthName(language: string, year: number, month: number): string {
  return new Intl.DateTimeFormat(language, { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(Date.UTC(year, month - 1, 1)),
  );
}
