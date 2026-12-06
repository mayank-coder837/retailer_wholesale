import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { Button } from "@/components/ui/button";
import { KeyRecovery } from "@/routes/key-recovery";

/** Settings → This PC → Data protection: sealed salaries, IBANs and backups, and the recovery key the owner prints. */
export function DataProtection({ onProblem }: { onProblem: (code: string | null) => void }) {
  const { t } = useTranslation();
  const api = useApi();
  const [key, setKey] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const status = useQuery({
    queryKey: ["protection"],
    queryFn: async () => {
      const { data } = await api.GET("/system/protection");
      if (!data) throw new Error("forbidden");
      return data;
    },
    retry: false,
  });
  const protect = useMutation({
    mutationFn: () => window.smartbiz!.runtime!.protect(),
    onSuccess: (result) => {
      onProblem(result.ok ? null : result.code);
      if (result.ok) {
        setKey(result.recoveryKey);
        setSaved(false);
        void status.refetch();
      }
    },
  });

  if (!status.data) return null;
  const on = status.data.fields_protected;

  return (
    <section className="flex flex-col gap-3 rounded-lg border bg-card p-5" aria-label={t("protection.title")}>
      <h2 className="text-lg font-semibold">{t("protection.title")}</h2>
      <p className="text-sm text-muted-foreground">{t("protection.intro")}</p>
      <p role="status" className="text-sm font-medium">
        {on ? t("protection.on") : t("protection.off")}
      </p>
      {on && status.data.backups_plain_count > 0 && (
        <p className="text-sm">{t("protection.plainBackups", { count: status.data.backups_plain_count })}</p>
      )}
      {!key && (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            className="self-start"
            variant={on ? "outline" : "default"}
            disabled={protect.isPending}
            onClick={() => protect.mutate()}
          >
            {on ? t("protection.showKey") : t("protection.turnOn")}
          </Button>
          <span className="text-xs text-muted-foreground">{t("thisPc.adminHint")}</span>
        </div>
      )}
      {key && (
        <div
          className="flex flex-col gap-3 rounded-md border p-4"
          role="region"
          aria-label={t("protection.keyTitle")}
        >
          <p className="text-sm">{t("protection.keyHelp")}</p>
          <p
            dir="ltr"
            className="select-all break-words font-mono text-lg tracking-wide"
            data-testid="recovery-key"
          >
            {key}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="outline" onClick={() => window.print()}>
              {t("protection.print")}
            </Button>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
              {t("protection.saved")}
            </label>
            <Button disabled={!saved} onClick={() => setKey(null)}>
              {t("protection.done")}
            </Button>
          </div>
        </div>
      )}
      {on && <KeyRecovery />}
    </section>
  );
}
