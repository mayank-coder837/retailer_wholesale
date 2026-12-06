import { Link, useParams } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { ICONS } from "@/assets/icons";
import { FEATURE_GROUPS, findFeature } from "@/shell/features";

/**
 * A feature that is in the plan but not built yet: what it will do and where it sits in the build plan, so the
 * rail never leads to a dead page. Opens at /soon/<feature id>.
 */
export function SoonPage() {
  const { t } = useTranslation();
  const { feature } = useParams({ strict: false }) as { feature: string };
  const f = findFeature(feature);
  if (!f) {
    return (
      <section className="rounded-[1.75rem] border-[1.5px] bg-card p-8">
        <h1 className="font-display text-3xl font-medium">{t("soon.unknown")}</h1>
        <Link to="/dashboard" className="mt-4 inline-block font-semibold underline">
          {t("soon.back")}
        </Link>
      </section>
    );
  }
  return (
    <section className="flex flex-col gap-4">
      <Link
        to="/dashboard"
        className="self-start rounded-full border-[1.5px] bg-card px-4 py-2 text-sm font-semibold hover:bg-muted"
      >
        ← {t("soon.back")}
      </Link>
      <div className="flex flex-wrap items-center gap-5 rounded-[1.75rem] border-[1.5px] bg-card p-[clamp(1.25rem,2.6vw,2rem)]">
        <img src={ICONS[f.icon]} alt="" width={76} height={76} className="block flex-none" />
        <div className="min-w-0 flex-1 basis-64">
          <p className="text-sm text-muted-foreground">{t(`rail.groups.${groupOf(f.id)}.title`)}</p>
          <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
            {t(`features.${f.id}.title`)}
          </h1>
          <p className="mt-2 max-w-3xl text-[0.95rem]">{t(`features.${f.id}.desc`)}</p>
        </div>
        <span className="rounded-full bg-accent-soft px-3 py-1 text-xs font-bold text-accent-foreground">
          {t("rail.soon")}
        </span>
      </div>
      <p className="text-sm text-muted-foreground">{t("soon.note")}</p>
    </section>
  );
}

function groupOf(id: string): string {
  return FEATURE_GROUPS.find((g) => g.features.some((f) => f.id === id))?.id ?? "behind";
}
