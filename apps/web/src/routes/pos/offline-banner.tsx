import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import type { OfflineQueue } from "@/routes/pos/offline-queue";

/** Shows the sales kept on this PC because the branch PC could not be reached, and the ones it refused. */
export function OfflineBanner({ queue }: { queue: OfflineQueue }) {
  const { t, i18n } = useTranslation();
  if (queue.items.length === 0) return null;
  const refused = queue.items.filter((i) => i.failed);
  const time = (iso: string) =>
    new Intl.DateTimeFormat(i18n.language, { timeStyle: "short", timeZone: "Asia/Dubai" }).format(
      new Date(iso),
    );
  return (
    <section
      aria-label={t("till.offline.title")}
      className="flex flex-col gap-2 rounded-[1.25rem] border-[1.5px] border-accent bg-accent-soft p-4"
    >
      {queue.waiting > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2" role="status">
          <p className="font-semibold">{t("till.offline.waiting", { count: queue.waiting })}</p>
          <Button size="sm" variant="outline" onClick={() => void queue.flush()}>
            {t("till.offline.sendNow")}
          </Button>
        </div>
      )}
      {refused.map((sale) => (
        <div
          key={sale.key}
          className="flex flex-wrap items-center justify-between gap-2 text-sm"
          role="alert"
        >
          <span className="text-destructive">
            {t("till.offline.refused", {
              time: time(sale.at),
              total: sale.total,
              reason: t(`till.errors.${sale.failed}`, { defaultValue: t("till.errors.generic") }),
            })}
          </span>
          <Button size="sm" variant="ghost" onClick={() => queue.discard(sale.key)}>
            {t("till.offline.discard")}
          </Button>
        </div>
      ))}
    </section>
  );
}
