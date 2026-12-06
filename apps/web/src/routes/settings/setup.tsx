import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { SETUP_GROUPS } from "@/routes/settings/setup-items";

/** Setup (B10): every place the business is set up, in one list grouped the way a trader thinks. */
export function SetupPage() {
  const { t } = useTranslation();
  const isDesktop = !!window.smartbiz?.isDesktop;
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("setup.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("setup.intro")}</p>
      </header>
      <div className="grid gap-x-8 gap-y-7 sm:grid-cols-2">
        {SETUP_GROUPS.map((g) => (
          <section key={g.id} aria-label={t(`setup.groups.${g.id}`)} className="flex flex-col gap-2">
            <h2 className="font-display text-xl font-semibold tracking-tight">{t(`setup.groups.${g.id}`)}</h2>
            <ul className="flex list-none flex-col divide-y rounded-[1.25rem] border-[1.5px] bg-card p-0">
              {g.items
                .filter((i) => !i.desktopOnly || isDesktop)
                .map((i) => (
                  <li key={i.id} className="px-4 py-2.5">
                    <Link to={i.to} className="font-semibold underline-offset-2 hover:underline">
                      {t(`setup.items.${i.id}.title`)}
                    </Link>
                    <p className="text-sm text-muted-foreground">{t(`setup.items.${i.id}.what`)}</p>
                  </li>
                ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
