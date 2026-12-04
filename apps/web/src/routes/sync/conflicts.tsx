import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { Button } from "@/components/ui/button";
import { errorCode, unwrap } from "@/routes/catalog/queries";

function useConflicts(openOnly: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: ["sync", "conflicts", openOnly],
    queryFn: async () =>
      unwrap(await api.GET("/sync/conflicts", { params: { query: { open_only: openOnly } } })),
  });
}

function useRestore() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(
        await api.POST("/sync/conflicts/{conflict_id}/restore", { params: { path: { conflict_id: id } } }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["sync", "conflicts"] }),
  });
}

/** A stored value as a person reads it. */
function show(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

/**
 * Sync conflicts (B8): when two places change the same field of a customer, item or other master record, the
 * later edit (or head office, for a control field) is kept and the other value is listed here. Restoring puts the
 * lost value back as a new edit made by you, which then wins everywhere.
 */
export function SyncConflictsPage() {
  const { t, i18n } = useTranslation();
  const [openOnly, setOpenOnly] = useState(true);
  const conflicts = useConflicts(openOnly);
  const restore = useRestore();
  const when = (iso: string | null) =>
    iso
      ? new Intl.DateTimeFormat(i18n.language, {
          dateStyle: "medium",
          timeStyle: "short",
          timeZone: "Asia/Dubai",
        }).format(new Date(iso))
      : "—";
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("syncConflicts.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("syncConflicts.intro")}</p>
      </header>
      <label className="flex items-center gap-2 text-sm font-medium">
        <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} />
        {t("syncConflicts.openOnly")}
      </label>
      {conflicts.isError && (
        <p role="alert" className="text-destructive">
          {t(`syncConflicts.errors.${errorCode(conflicts.error)}`, {
            defaultValue: t("syncConflicts.errors.generic"),
          })}
        </p>
      )}
      {conflicts.data && conflicts.data.length === 0 && (
        <p className="text-muted-foreground">{t("syncConflicts.none")}</p>
      )}
      {conflicts.data && conflicts.data.length > 0 && (
        <ul className="flex list-none flex-col gap-3 p-0">
          {conflicts.data.map((c) => (
            <li
              key={c.id}
              className="flex flex-col gap-2 rounded-[1.25rem] border-[1.5px] bg-card p-4 text-sm"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-semibold">
                  {t("syncConflicts.what", {
                    table: c.table_name.replace(/_/g, " "),
                    field: c.field.replace(/_/g, " "),
                  })}
                </p>
                <p className="text-xs text-muted-foreground">{when(c.created_at)}</p>
              </div>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                <dt className="text-muted-foreground">{t("syncConflicts.kept")}</dt>
                <dd className="font-semibold" dir="auto">
                  {show(c.kept_value)}
                </dd>
                <dt className="text-muted-foreground">{t("syncConflicts.lost")}</dt>
                <dd dir="auto">{show(c.lost_value)}</dd>
                <dt className="text-muted-foreground">{t("syncConflicts.why")}</dt>
                <dd>{t(`syncConflicts.reason.${c.reason}`, { defaultValue: c.reason })}</dd>
              </dl>
              {c.resolved_at ? (
                <p className="text-muted-foreground">
                  {t("syncConflicts.resolved", { when: when(c.resolved_at) })}
                </p>
              ) : (
                <div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={restore.isPending}
                    onClick={() => restore.mutate(c.id)}
                  >
                    {t("syncConflicts.restore")}
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {restore.isError && (
        <p role="alert" className="text-destructive">
          {t(`syncConflicts.errors.${errorCode(restore.error)}`, {
            defaultValue: t("syncConflicts.errors.generic"),
          })}
        </p>
      )}
    </div>
  );
}
