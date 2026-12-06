import { useQuery } from "@tanstack/react-query";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { unwrap } from "@/routes/catalog/queries";

export type SheetData = components["schemas"]["StatementSheetOut"];
export type SheetRow = components["schemas"]["SheetRowOut"];

/** Every column a sheet can show, in the order they appear; "date" is always on. */
export const SHEET_COLUMNS = [
  "date",
  "invoice",
  "paid_for",
  "type",
  "narration",
  "bill",
  "paid",
  "balance",
  "due",
  "days",
] as const;
export type SheetColumn = (typeof SHEET_COLUMNS)[number];
/** What is on when the page opens: the columns of the sheet the founder keeps by hand. */
export const DEFAULT_COLUMNS: SheetColumn[] = ["date", "invoice", "paid_for", "bill", "paid", "balance"];

export type SheetChoice = {
  partyId: string;
  side: "customer" | "supplier";
  view: "statement" | "pending";
  from: string;
  to: string;
  includeSettled: boolean;
  columns: SheetColumn[];
};

/** The query every part of the sheet shares: the preview and the file ask for the same thing. */
export function sheetQuery(businessId: string, c: SheetChoice) {
  return {
    business_id: businessId,
    side: c.side,
    view: c.view,
    ...(c.from ? { from: c.from } : {}),
    ...(c.to ? { to: c.to } : {}),
    include_settled: c.view === "pending" && c.includeSettled,
    columns: SHEET_COLUMNS.filter((k) => c.columns.includes(k) || k === "date").join(","),
  };
}

export function useStatementSheet(businessId: string | undefined, c: SheetChoice) {
  const api = useApi();
  return useQuery({
    queryKey: ["statement-sheet", businessId, c],
    enabled: !!businessId && !!c.partyId,
    queryFn: async () =>
      unwrap(
        await api.GET("/parties/{party_id}/statement-sheet", {
          params: { path: { party_id: c.partyId }, query: sheetQuery(businessId!, c) },
        }),
      ),
  });
}

/** Saves the sheet as an Excel or CSV file with exactly the rows and columns on screen. */
export async function downloadSheet(
  api: ReturnType<typeof useApi>,
  businessId: string,
  c: SheetChoice,
  format: "xlsx" | "csv",
  lang: "en" | "ar",
): Promise<void> {
  const result = await api.GET("/parties/{party_id}/statement-sheet/file", {
    params: { path: { party_id: c.partyId }, query: { ...sheetQuery(businessId, c), format, lang } },
    parseAs: "blob",
  });
  const blob = unwrap(result as { data?: Blob; error?: unknown });
  if (typeof URL.createObjectURL !== "function") return; // no file system to save to (a test)
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `statement-${c.side}-${c.to || "all"}.${format}`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
