import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { Button } from "@/components/ui/button";

/** The recovery key is lost: the owner asks, waits, and the platform administrator releases it (docs/data-protection.md). */
export function KeyRecovery() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const escrow = useQuery({
    queryKey: ["escrow"],
    queryFn: async () => {
      const { data } = await api.GET("/system/protection/escrow");
      if (!data) throw new Error("forbidden");
      return data;
    },
    retry: false,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["escrow"] });
  const ask = useMutation({
    mutationFn: async () => {
      const { error } = await api.POST("/system/protection/recovery-requests", { body: { reason } });
      if (error) throw new Error((error as { code?: string }).code ?? "failed");
    },
    onSuccess: () => {
      setProblem(null);
      setOpen(false);
      setReason("");
      void refresh();
    },
    onError: (e) => setProblem(e.message),
  });
  const cancel = useMutation({
    mutationFn: async (id: string) => {
      await api.POST("/system/protection/recovery-requests/{request_id}/cancel", {
        params: { path: { request_id: id } },
      });
    },
    onSuccess: () => void refresh(),
  });

  if (!escrow.data) return null; // not the owner, or protection never turned on
  const when = (iso: string) =>
    new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
  const waiting = escrow.data.requests.find((r) => r.status === "pending");
  const released = escrow.data.requests.find((r) => r.status === "released");

  return (
    <div className="flex flex-col gap-2 border-t pt-3" role="region" aria-label={t("recovery.title")}>
      <h3 className="font-medium">{t("recovery.title")}</h3>
      {!escrow.data.active && <p className="text-sm text-muted-foreground">{t("recovery.noEscrow")}</p>}
      {escrow.data.active && !waiting && !open && (
        <>
          <p className="text-sm text-muted-foreground">
            {t("recovery.intro", { hours: escrow.data.wait_hours })}
          </p>
          {released && (
            <p role="status" className="text-sm">
              {t("recovery.released", { date: when(released.released_at ?? released.created_at) })}
            </p>
          )}
          <Button variant="outline" className="self-start" onClick={() => setOpen(true)}>
            {t("recovery.lost")}
          </Button>
        </>
      )}
      {open && (
        <div className="flex flex-col gap-2">
          <label className="text-sm" htmlFor="recovery-reason">
            {t("recovery.reasonLabel")}
          </label>
          <textarea
            id="recovery-reason"
            className="min-h-20 rounded-md border bg-background p-2 text-sm"
            value={reason}
            maxLength={500}
            onChange={(e) => setReason(e.target.value)}
          />
          {problem && (
            <p role="alert" className="text-sm text-destructive">
              {t(`recovery.errors.${problem}`, { defaultValue: t("recovery.errors.failed") })}
            </p>
          )}
          <div className="flex gap-2">
            <Button disabled={reason.trim().length < 10 || ask.isPending} onClick={() => ask.mutate()}>
              {t("recovery.send")}
            </Button>
            <Button variant="outline" onClick={() => setOpen(false)}>
              {t("protection.cancel")}
            </Button>
          </div>
        </div>
      )}
      {waiting && (
        <div className="flex flex-col gap-2 rounded-md border p-3" role="status">
          <p className="text-sm">{t("recovery.waiting", { date: when(waiting.release_after) })}</p>
          <Button
            variant="outline"
            className="self-start"
            disabled={cancel.isPending}
            onClick={() => cancel.mutate(waiting.id)}
          >
            {t("recovery.cancel")}
          </Button>
        </div>
      )}
    </div>
  );
}
