import { Link, useRouterState } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ICONS } from "@/assets/icons";
import { cn } from "@/lib/utils";
import { FEATURE_GROUPS, featurePath, type Feature } from "@/shell/features";

/** The feature the current page belongs to: the longest feature path that is the page or a parent of it. */
function currentFeature(path: string, features: Feature[]): Feature | undefined {
  let best: Feature | undefined;
  for (const f of features) {
    const p = featurePath(f);
    const hit = path === p || path.startsWith(`${p}/`);
    if (hit && (!best || p.length > featurePath(best).length)) best = f;
  }
  return best;
}

/**
 * "All features": every screen, in six dropdown groups on the right of the page. The group holding the current
 * page opens by itself, a search opens every group that has a match, and the rest stay as the person left them.
 */
export function FeatureRail({ query }: { query: string }) {
  const { t } = useTranslation();
  const path = useRouterState({ select: (s) => s.location.pathname });
  const [saved, setSaved] = useState<Record<string, boolean>>({});
  const needle = query.trim().toLowerCase();
  const isDesktop = !!window.smartbiz?.isDesktop;

  const visible = (f: Feature) => !f.desktopOnly || isDesktop;
  const all = FEATURE_GROUPS.flatMap((g) => g.features.filter(visible));
  const current = currentFeature(path, all);

  const groups = FEATURE_GROUPS.map((g) => {
    const groupTitle = t(`rail.groups.${g.id}.title`);
    const features = g.features
      .filter(visible)
      .filter(
        (f) =>
          !needle ||
          t(`features.${f.id}.title`).toLowerCase().includes(needle) ||
          groupTitle.toLowerCase().includes(needle),
      );
    return { group: g, title: groupTitle, features };
  }).filter((g) => g.features.length > 0);
  const total = groups.reduce((n, g) => n + g.features.length, 0);

  return (
    <nav
      aria-label={t("rail.title")}
      className="sticky top-4 flex max-h-[calc(100vh-2rem)] flex-col overflow-auto rounded-[1.6rem] border-[1.5px] bg-card p-3.5"
    >
      <div className="flex items-baseline justify-between gap-2 px-2 pb-2.5">
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("rail.title")}</h2>
        <span className="text-xs text-muted-foreground">{t("rail.count", { count: total })}</span>
      </div>
      {groups.length === 0 && <p className="px-2 py-2 text-sm text-muted-foreground">{t("rail.noMatch")}</p>}
      {groups.map(({ group, title, features }) => {
        const hasCurrent = features.some((f) => f.id === current?.id);
        const open = needle ? true : (saved[group.id] ?? hasCurrent);
        const panelId = `rail-${group.id}`;
        return (
          <div key={group.id} className="py-0.5">
            <button
              type="button"
              aria-expanded={open}
              aria-controls={panelId}
              onClick={() => setSaved((s) => ({ ...s, [group.id]: !open }))}
              className={cn(
                "flex w-full items-center gap-2.5 rounded-2xl px-2 py-2 text-start transition-colors duration-200 hover:bg-muted active:scale-[0.99]",
                open && "bg-muted",
              )}
            >
              <span className="grid size-6 flex-none place-items-center rounded-full bg-primary text-xs font-bold text-accent-soft">
                {group.number}
              </span>
              <span className="min-w-0 flex-1">
                <strong className="block text-[1.0625rem] leading-tight tracking-tight">{title}</strong>
                <span className="text-xs text-muted-foreground">{t(`rail.groups.${group.id}.sub`)}</span>
              </span>
              <span className="rounded-full bg-background px-2 py-0.5 text-xs font-bold text-muted-foreground">
                {features.length}
              </span>
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden
                className={cn(
                  "flex-none transition-transform duration-300 ease-[var(--ease-soft)]",
                  open && "rotate-180",
                )}
              >
                <path d="M6 9l6 6 6-6" />
              </svg>
            </button>
            {/* The panel is always drawn and its height eases between 0 and its content, so it slides instead of
                appearing; while closed it is inert, so its links cannot be tabbed to or read out. */}
            <div className="rail-panel" data-open={open} aria-hidden={!open} inert={!open}>
              <div>
                <ul id={panelId} className="flex list-none flex-col gap-0.5 pb-1.5 pe-0 ps-1.5 pt-1">
                  {features.map((f) => {
                    const on = f.id === current?.id;
                    const soon = !f.target;
                    return (
                      <li key={f.id}>
                        <Link
                          to={featurePath(f)}
                          aria-current={on ? "page" : undefined}
                          className={cn(
                            "flex items-center gap-2.5 rounded-2xl py-1.5 pe-2.5 ps-2 text-sm font-semibold transition-[background-color,box-shadow,transform] duration-200 hover:bg-muted hover:translate-x-0.5 rtl:hover:-translate-x-0.5",
                            on &&
                              "bg-accent-soft/60 shadow-[inset_0_0_0_1.5px_var(--accent)] hover:bg-accent-soft/60",
                          )}
                        >
                          <img
                            src={ICONS[f.icon]}
                            alt=""
                            width={34}
                            height={34}
                            className="block flex-none"
                          />
                          <span className="min-w-0 flex-1">{t(`features.${f.id}.title`)}</span>
                          {soon && (
                            <span className="rounded-full bg-accent-soft px-2 py-0.5 text-[0.625rem] font-bold text-accent-foreground">
                              {t("rail.soon")}
                            </span>
                          )}
                          {f.key && (
                            <kbd className="rounded-md border bg-card px-1.5 text-[0.6875rem] font-bold text-muted-foreground">
                              {f.key}
                            </kbd>
                          )}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            </div>
          </div>
        );
      })}
    </nav>
  );
}
