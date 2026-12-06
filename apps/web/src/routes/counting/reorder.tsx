import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useBranches } from "@/routes/accounts/queries";
import { unwrap, useProducts } from "@/routes/catalog/queries";
import { useWarehouses } from "@/routes/inventory/queries";
import { partyName, useParties } from "@/routes/parties/queries";
import { parseScaled } from "@/routes/pos/pos-math";
import { useBusiness } from "@/shell/use-business";
import { problemText } from "@/lib/problem";

type Level = components["schemas"]["ReorderLevelDetailOut"];
type Suggestion = components["schemas"]["SuggestionOut"];

function useLevels(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["reorder", "levels", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/reorder/levels", { params: { query: { business_id: businessId! } } })),
  });
}

function useSuggestions(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["reorder", "suggestions", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/reorder/suggestions", { params: { query: { business_id: businessId! } } })),
  });
}

function usePutLevel() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["ReorderLevelIn"]) =>
      unwrap(await api.PUT("/reorder/levels", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reorder"] }),
  });
}

function useDeleteLevel() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (levelId: string) => {
      const result = await api.DELETE("/reorder/levels/{level_id}", {
        params: { path: { level_id: levelId } },
      });
      if (result.error !== undefined) throw result.error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reorder"] }),
  });
}

function useDraftPo() {
  const api = useApi();
  return useMutation({
    mutationFn: async (body: components["schemas"]["DraftPoIn"]) =>
      unwrap(await api.POST("/reorder/draft-purchase-order", { body })),
  });
}

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {problemText(t, "reorder.errors", error, "reorder.errors.generic")}
    </p>
  );
}

/** "12.000000" as "12". */
function plain(v: string): string {
  return v.includes(".") ? v.replace(/\.?0+$/, "") : v;
}

function Suggestions({ businessId, items }: { businessId: string; items: Suggestion[] }) {
  const { t, i18n } = useTranslation();
  const branches = useBranches(businessId);
  const warehouses = useWarehouses((branches.data ?? []).map((b) => b.id));
  const suppliers = useParties("", "supplier");
  const draft = useDraftPo();
  const [qty, setQty] = useState<Record<string, string>>({});
  const [skip, setSkip] = useState<Set<string>>(new Set());
  const [supplierId, setSupplierId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const warehouseList = warehouses.data ?? [];
  const warehouse = warehouseList.find((w) => w.id === (warehouseId || warehouseList[0]?.id));
  const supplier = supplierId || suppliers.data?.[0]?.id || "";
  const label = (x: { name_en: string; name_ar: string }) => (i18n.language === "ar" ? x.name_ar : x.name_en);
  const qtyOf = (s: Suggestion) => (qty[s.variant_id] ?? plain(s.suggested_qty)).trim();
  const picked = items.filter((s) => !skip.has(s.variant_id));
  const allValid = picked.length > 0 && picked.every((s) => (parseScaled(qtyOf(s), 6) ?? 0n) > 0n);
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Dubai" });

  if (items.length === 0) {
    return <p className="text-muted-foreground">{t("reorder.nothingLow")}</p>;
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
        <table className="w-full min-w-[40rem] border-collapse text-sm">
          <thead>
            <tr className="bg-muted text-xs text-muted-foreground">
              <th scope="col" className="px-3 py-2.5">
                <span className="sr-only">{t("reorder.order")}</span>
              </th>
              <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                {t("reorder.col.item")}
              </th>
              <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                {t("reorder.col.onHand")}
              </th>
              <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                {t("reorder.col.min")}
              </th>
              <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                {t("reorder.col.sold")}
              </th>
              <th scope="col" className="px-4 py-2.5 text-end font-semibold">
                {t("reorder.col.order")}
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((s) => (
              <tr key={s.variant_id} className="border-t">
                <td className="px-3 py-2">
                  <input
                    type="checkbox"
                    aria-label={t("reorder.includeFor", { item: label(s) })}
                    checked={!skip.has(s.variant_id)}
                    onChange={(e) => {
                      const next = new Set(skip);
                      if (e.target.checked) next.delete(s.variant_id);
                      else next.add(s.variant_id);
                      setSkip(next);
                    }}
                  />
                </td>
                <th scope="row" className="px-2 py-2 text-start font-semibold">
                  {label(s)}
                  <span className="block text-xs font-normal text-muted-foreground">{s.sku}</span>
                </th>
                <td className="px-2 py-2 text-end tabular-nums">{plain(s.on_hand)}</td>
                <td className="px-2 py-2 text-end tabular-nums">{plain(s.min_qty)}</td>
                <td className="px-2 py-2 text-end tabular-nums">{plain(s.sold_30d)}</td>
                <td className="px-4 py-2 text-end">
                  <input
                    inputMode="decimal"
                    aria-label={t("reorder.qtyFor", { item: label(s) })}
                    aria-invalid={(parseScaled(qtyOf(s), 6) ?? 0n) <= 0n || undefined}
                    className={cn(inputClass, "h-9 w-24 text-end tabular-nums")}
                    value={qtyOf(s)}
                    onChange={(e) => setQty({ ...qty, [s.variant_id]: e.target.value })}
                  />
                  <span className="ms-1 text-xs text-muted-foreground">{s.base_unit}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("reorder.supplier")}
          <select
            className={cn(inputClass, "w-60")}
            value={supplier}
            onChange={(e) => setSupplierId(e.target.value)}
          >
            {(suppliers.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {partyName(p, i18n.language)}
              </option>
            ))}
          </select>
        </label>
        {warehouseList.length > 1 && (
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("reorder.warehouse")}
            <select
              className={cn(inputClass, "w-52")}
              value={warehouse?.id ?? ""}
              onChange={(e) => setWarehouseId(e.target.value)}
            >
              {warehouseList.map((w) => (
                <option key={w.id} value={w.id}>
                  {label(w)}
                </option>
              ))}
            </select>
          </label>
        )}
        <Button
          disabled={!allValid || !supplier || !warehouse || draft.isPending}
          onClick={() =>
            warehouse &&
            draft.mutate({
              business_id: businessId,
              branch_id: warehouse.branch_id,
              warehouse_id: warehouse.id,
              party_id: supplier,
              doc_date: today,
              lines: picked.map((s) => ({ variant_id: s.variant_id, qty: qtyOf(s) })),
            })
          }
        >
          {t("reorder.makePo", { count: picked.length })}
        </Button>
      </div>
      {!suppliers.isPending && (suppliers.data?.length ?? 0) === 0 && (
        <p className="text-sm text-muted-foreground">{t("reorder.noSupplier")}</p>
      )}
      {draft.isError && <ErrorLine error={draft.error} />}
      {draft.data && (
        <p role="status" className="rounded-xl bg-accent-soft px-3 py-2 text-sm font-semibold">
          {t("reorder.made", { count: draft.data.lines })}{" "}
          <Link
            to="/purchases/$docId"
            params={{ docId: draft.data.document_id }}
            className="underline underline-offset-2"
          >
            {t("reorder.open")}
          </Link>
        </p>
      )}
    </div>
  );
}

function Levels({ businessId, levels }: { businessId: string; levels: Level[] }) {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const put = usePutLevel();
  const remove = useDeleteLevel();
  const [q, setQ] = useState("");
  const products = useProducts(q.trim());
  const [pick, setPick] = useState<{ variantId: string; name: string } | null>(null);
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const [error, setError] = useState<unknown>(null);
  const minOk = parseScaled(min, 6) !== null && min.trim() !== "";
  const maxOk = max.trim() === "" || parseScaled(max, 6) !== null;
  const label = (x: { name_en: string; name_ar: string }) => (i18n.language === "ar" ? x.name_ar : x.name_en);

  async function choose(productId: string) {
    setError(null);
    try {
      const p = unwrap(
        await api.GET("/products/{product_id}", { params: { path: { product_id: productId } } }),
      );
      const variant = p.variants.find((v) => !v.archived_at);
      if (variant) setPick({ variantId: variant.id, name: label(p) });
      setQ("");
    } catch (e) {
      setError(e);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      {levels.length === 0 ? (
        <p className="text-muted-foreground">{t("reorder.noLevels")}</p>
      ) : (
        <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
          <table className="w-full min-w-[34rem] border-collapse text-sm">
            <thead>
              <tr className="bg-muted text-xs text-muted-foreground">
                <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                  {t("reorder.col.item")}
                </th>
                <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                  {t("reorder.col.onHand")}
                </th>
                <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                  {t("reorder.col.min")}
                </th>
                <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                  {t("reorder.col.max")}
                </th>
                <th scope="col" className="px-2 py-2.5">
                  <span className="sr-only">{t("reorder.remove")}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {levels.map((l) => (
                <tr key={l.id} className="border-t">
                  <th scope="row" className="px-4 py-2 text-start font-semibold">
                    {label(l)}
                    <span className="block text-xs font-normal text-muted-foreground">{l.sku}</span>
                  </th>
                  <td className="px-2 py-2 text-end tabular-nums">{plain(l.on_hand)}</td>
                  <td className="px-2 py-2 text-end tabular-nums">{plain(l.min_qty)}</td>
                  <td className="px-2 py-2 text-end tabular-nums">{l.max_qty ? plain(l.max_qty) : "—"}</td>
                  <td className="px-2 py-2 text-end">
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={t("reorder.removeFor", { item: label(l) })}
                      disabled={remove.isPending}
                      onClick={() => remove.mutate(l.id)}
                    >
                      ✕
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <form
        className="flex flex-col gap-2 rounded-[1.25rem] border-[1.5px] bg-card p-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!pick || !minOk || !maxOk) return;
          put.mutate(
            {
              business_id: businessId,
              variant_id: pick.variantId,
              min_qty: min.trim(),
              max_qty: max.trim() === "" ? null : max.trim(),
            },
            {
              onSuccess: () => {
                setPick(null);
                setMin("");
                setMax("");
              },
            },
          );
        }}
      >
        <h3 className="text-sm font-semibold">{t("reorder.setLevel")}</h3>
        {pick ? (
          <p className="text-sm font-semibold">
            {pick.name}{" "}
            <Button type="button" size="sm" variant="ghost" onClick={() => setPick(null)}>
              {t("reorder.change")}
            </Button>
          </p>
        ) : (
          <>
            <label className="flex flex-col gap-1 text-sm font-medium">
              {t("reorder.findItem")}
              <input
                type="search"
                className={cn(inputClass, "max-w-md")}
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </label>
            {q.trim() !== "" && (
              <ul className="flex list-none flex-wrap gap-2 p-0">
                {(products.data ?? []).slice(0, 8).map((p) => (
                  <li key={p.id}>
                    <Button type="button" variant="outline" size="sm" onClick={() => void choose(p.id)}>
                      {label(p)}
                      <span className="text-xs text-muted-foreground">{p.sku}</span>
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("reorder.min")}
            <input
              inputMode="decimal"
              className={cn(inputClass, "w-28 tabular-nums")}
              aria-invalid={(min.trim() !== "" && !minOk) || undefined}
              value={min}
              onChange={(e) => setMin(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("reorder.max")}
            <input
              inputMode="decimal"
              className={cn(inputClass, "w-28 tabular-nums")}
              aria-invalid={!maxOk || undefined}
              value={max}
              onChange={(e) => setMax(e.target.value)}
            />
          </label>
          <Button type="submit" disabled={!pick || !minOk || !maxOk || put.isPending}>
            {t("reorder.saveLevel")}
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">{t("reorder.maxHint")}</p>
        {put.isError && <ErrorLine error={put.error} />}
        {remove.isError && <ErrorLine error={remove.error} />}
        {error !== null && <ErrorLine error={error} />}
      </form>
    </div>
  );
}

/** Reorder (B5): the minimum each item should not fall under, what is low now, and a draft purchase order. */
export function ReorderPage() {
  const { t } = useTranslation();
  const { current } = useBusiness();
  const levels = useLevels(current?.id);
  const suggestions = useSuggestions(current?.id);
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("reorder.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("reorder.intro")}</p>
      </header>
      {current && (
        <>
          <section aria-label={t("reorder.low")} className="flex flex-col gap-2">
            <h2 className="font-display text-xl font-semibold tracking-tight">{t("reorder.low")}</h2>
            {suggestions.isError && <ErrorLine error={suggestions.error} />}
            {suggestions.data && <Suggestions businessId={current.id} items={suggestions.data} />}
          </section>
          <section aria-label={t("reorder.levels")} className="flex flex-col gap-2">
            <h2 className="font-display text-xl font-semibold tracking-tight">{t("reorder.levels")}</h2>
            {levels.isError && <ErrorLine error={levels.error} />}
            {levels.data && <Levels businessId={current.id} levels={levels.data} />}
          </section>
        </>
      )}
    </div>
  );
}
