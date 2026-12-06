import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { Button } from "@/components/ui/button";
import { unwrap } from "@/routes/catalog/queries";
import { problemText } from "@/lib/problem";

/** Saves a report as an Excel or CSV file; the API builds and names it. */
async function download(
  api: ReturnType<typeof useApi>,
  report: string,
  businessId: string,
  format: "xlsx" | "csv",
  from?: string,
  to?: string,
): Promise<void> {
  const result = await api.GET("/exports/{report}", {
    params: {
      path: { report },
      query: { business_id: businessId, format, ...(from ? { from } : {}), ...(to ? { to } : {}) },
    },
    parseAs: "blob",
  });
  const blob = unwrap(result as { data?: Blob; error?: unknown });
  if (typeof URL.createObjectURL !== "function") return; // no file system to save to (a test)
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${report}${from && to ? `-${from}_${to}` : ""}.${format}`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Excel, CSV and print (the print dialog also saves a PDF) for a report on screen. Hidden on paper. */
export function ExportBar({
  report,
  businessId,
  from,
  to,
}: {
  /** The export's key, or none when the report has no file. */
  report: string | null;
  businessId: string;
  from?: string;
  to?: string;
}) {
  const { t } = useTranslation();
  const api = useApi();
  const [error, setError] = useState<unknown>(null);
  const run = (format: "xlsx" | "csv") => {
    setError(null);
    if (report) download(api, report, businessId, format, from, to).catch(setError);
  };
  return (
    <div className="flex flex-wrap items-center gap-2 print:hidden">
      {report && (
        <>
          <Button size="sm" variant="outline" onClick={() => run("xlsx")}>
            {t("reports.export.excel")}
          </Button>
          <Button size="sm" variant="outline" onClick={() => run("csv")}>
            {t("reports.export.csv")}
          </Button>
        </>
      )}
      <Button size="sm" variant="outline" onClick={() => window.print()}>
        {t("reports.export.print")}
      </Button>
      {error !== null && (
        <span role="alert" className="text-sm text-destructive">
          {problemText(t, "reports.errors", error, "reports.errors.generic")}
        </span>
      )}
    </div>
  );
}
