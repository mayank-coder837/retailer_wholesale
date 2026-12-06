import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, Navigate, Outlet, useNavigate, useRouterState } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import product from "@smartbiz/config";

import { useApi } from "@/api/use-api";
import { useSession } from "@/auth/use-session";
import { inputClass } from "@/components/field";
import { LanguageSwitch } from "@/components/language-switch";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { FeatureRail } from "@/shell/feature-rail";
import { ServerStatus } from "@/shell/server-status";
import { ThemeToggle } from "@/theme/theme-toggle";
import { useDesktopShortcuts } from "@/shell/shortcuts";
import { BusinessContext, rememberedBusinessKey, type Business } from "@/shell/use-business";

function readRemembered(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

/** The product's mark: a gold tile with an S, beside the name. */
function Brand() {
  return (
    <Link to="/dashboard" className="flex items-center gap-3" aria-label={product.name}>
      <svg width="38" height="38" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="10" fill="var(--accent)" />
        <path
          d="M21 11c-1.2-1.6-3-2.2-5-2.2-2.6 0-4.5 1.3-4.5 3.2 0 4.6 9.5 2 9.5 7 0 2-2 3.2-5 3.2-2 0-3.8-.7-5-2.2"
          fill="none"
          stroke="var(--brand)"
          strokeWidth="3"
          strokeLinecap="round"
        />
      </svg>
      <span className="text-xl font-extrabold tracking-tight">{product.name}</span>
    </Link>
  );
}

/** The signed-in layout: guard, dark top bar, the page, and the feature rail (all screens) on the right. */
export function AppShell() {
  const { t } = useTranslation();
  const { status } = useSession();
  if (status === "loading") {
    return <p className="p-10 text-sm text-muted-foreground">{t("common.loading")}</p>;
  }
  if (status === "signed_out") return <Navigate to="/login" />;
  return <SignedInShell />;
}

function initials(name: string | undefined): string {
  const parts = (name ?? "").trim().split(/\s+/).filter(Boolean);
  return parts
    .slice(0, 2)
    .map((p) => p.charAt(0).toUpperCase())
    .join("");
}

function SignedInShell() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const session = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  useDesktopShortcuts();
  const [query, setQuery] = useState("");
  const railRef = useRef<HTMLDivElement>(null);

  const me = useQuery({
    queryKey: ["me", session.tenantId],
    queryFn: async () => {
      const { data, error } = await api.GET("/me");
      if (error || !data) throw error ?? new Error("me");
      return data;
    },
  });
  const businesses = useQuery({
    queryKey: ["businesses", session.tenantId],
    queryFn: async () => {
      const { data, error } = await api.GET("/businesses");
      if (error || !data) throw error ?? new Error("businesses");
      return data;
    },
  });

  // The choice is remembered per account; switching account reads that account's remembered business.
  const storageKey = rememberedBusinessKey(session.tenantId ?? "none");
  const [choice, setChoice] = useState<{ key: string; id: string } | null>(null);
  const selectedId = choice?.key === storageKey ? choice.id : readRemembered(storageKey);

  const list: Business[] = businesses.data ?? [];
  const businessValue = {
    businesses: list,
    current: list.find((b) => b.id === selectedId) ?? list[0] ?? null,
    select(id: string) {
      setChoice({ key: storageKey, id });
      try {
        localStorage.setItem(storageKey, id);
      } catch {
        // Not remembered; the choice still applies now.
      }
    },
  };

  async function switchAccount(tenantId: string) {
    const result = await session.switchTenant(tenantId);
    if (result.ok) {
      queryClient.clear();
      await navigate({ to: "/dashboard" });
    }
  }

  async function logout() {
    await session.logout();
    queryClient.clear();
    await navigate({ to: "/login" });
  }

  const businessName = (b: Business) => (i18n.language === "ar" ? b.legal_name_ar : b.legal_name_en);
  const memberships = me.data?.memberships ?? [];
  const dir = i18n.dir();
  const pagePath = useRouterState({ select: (s) => s.location.pathname });

  return (
    <BusinessContext.Provider value={businessValue}>
      <div className="flex min-h-screen flex-col">
        <header className="flex flex-wrap items-center gap-x-4 gap-y-3 bg-brand print:hidden px-[clamp(1rem,2.2vw,2rem)] py-4 text-brand-foreground">
          <Brand />
          {businessValue.businesses.length > 0 && (
            <label className="flex items-center gap-2 text-sm">
              <span className="text-brand-foreground/75">{t("shell.business")}</span>
              <select
                className={cn(inputClass, "w-auto text-foreground")}
                value={businessValue.current?.id ?? ""}
                onChange={(e) => businessValue.select(e.target.value)}
              >
                {businessValue.businesses.map((b) => (
                  <option key={b.id} value={b.id}>
                    {businessName(b)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {memberships.length > 1 && (
            <label className="flex items-center gap-2 text-sm">
              <span className="text-brand-foreground/75">{t("shell.account")}</span>
              <select
                className={cn(inputClass, "w-auto text-foreground")}
                value={session.tenantId ?? ""}
                onChange={(e) => void switchAccount(e.target.value)}
              >
                {memberships.map((m) => (
                  <option key={m.tenant_id} value={m.tenant_id}>
                    {m.tenant_name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="ms-auto flex h-10 min-w-[min(100%,16rem)] max-w-[30rem] flex-1 items-center gap-2 rounded-full bg-card px-4 text-sm text-foreground">
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              aria-hidden
              className="text-muted-foreground"
            >
              <circle cx="11" cy="11" r="7" />
              <path d="M20 20l-3.5-3.5" />
            </svg>
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t("rail.search")}
              aria-label={t("rail.search")}
              className="w-full bg-transparent outline-none placeholder:text-muted-foreground"
            />
          </label>
          {/* The white pill buttons keep dark text; only the name beside them takes the bar's light text. */}
          <div className="flex items-center gap-3 text-foreground">
            <Button
              variant="outline"
              size="sm"
              className="lg:hidden"
              onClick={() => railRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
            >
              {t("rail.jump")}
            </Button>
            <span className="hidden text-sm text-brand-foreground sm:inline" data-testid="user-name">
              {me.data?.user.full_name}
            </span>
            <span
              aria-hidden
              className="grid size-9 place-items-center rounded-full bg-accent text-sm font-bold text-accent-foreground"
            >
              {initials(me.data?.user.full_name)}
            </span>
            <LanguageSwitch />
            <ThemeToggle />
            <Button variant="outline" size="sm" onClick={() => void logout()}>
              {t("shell.logout")}
            </Button>
          </div>
        </header>

        {/* The page and the rail sit side by side with the rail always on the physical right, in English and
            in Arabic; each keeps its own text direction. On a narrow screen the rail drops below the page. */}
        <div
          dir="ltr"
          className="mx-auto flex w-full max-w-[120rem] flex-1 flex-wrap items-start gap-6 px-[clamp(1rem,2.2vw,2rem)] py-6"
        >
          <main dir={dir} className="min-w-0 flex-[999_1_36rem]">
            <div key={pagePath} className="page-enter">
              <Outlet />
            </div>
          </main>
          <div
            ref={railRef}
            dir={dir}
            className="min-w-[min(100%,18rem)] max-w-[23rem] flex-[1_1_20rem] print:hidden"
          >
            <FeatureRail query={query} />
          </div>
        </div>

        <footer className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t bg-card px-[clamp(1rem,2.2vw,2rem)] py-3">
          <ServerStatus />
        </footer>
      </div>
    </BusinessContext.Provider>
  );
}
