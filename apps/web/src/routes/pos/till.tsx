import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money, useAccounts, useBranches } from "@/routes/accounts/queries";
import { errorCode } from "@/routes/catalog/queries";
import { useWarehouses } from "@/routes/inventory/queries";
import { ZReportSlip } from "@/routes/pos/slips";
import { OfflineBanner } from "@/routes/pos/offline-banner";
import { useOfflineQueue } from "@/routes/pos/offline-queue";
import { ReturnsPanel } from "@/routes/pos/returns";
import { SaleScreen } from "@/routes/pos/sale-screen";
import {
  useCloseShift,
  useCreateRegister,
  useCurrentShift,
  useOpenShift,
  useRegisters,
  type ShiftSummary,
} from "@/routes/pos/queries";
import { useBusiness } from "@/shell/use-business";

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {t(`till.errors.${errorCode(error)}`, { defaultValue: t("till.errors.generic") })}
    </p>
  );
}

/**
 * The till (P2.10): open a shift on a register, ring up sales, see the running X report, and close with a cash
 * count. A sale is a posted invoice plus a receipt for each way of paying, so the books, VAT and stock follow
 * the proven sales rules. Walk-in sales are paid in full; selling to a named customer on account is not here yet.
 */
export function TillPage() {
  const { t } = useTranslation();
  const { current } = useBusiness();
  const registers = useRegisters(current?.id);
  const [chosen, setChosen] = useState("");
  const [closed, setClosed] = useState<ShiftSummary | null>(null);
  const list = (registers.data ?? []).filter((r) => !r.archived_at);
  const register = list.find((r) => r.id === chosen) ?? list[0];
  const shift = useCurrentShift(register?.id);

  return (
    <div className="flex max-w-6xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("till.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("till.intro")}</p>
      </header>

      {registers.isError && <ErrorLine error={registers.error} />}
      {registers.data && list.length === 0 && current && <SetupRegister businessId={current.id} />}

      {register && (
        <>
          {list.length > 1 && (
            <label className="flex max-w-xs flex-col gap-1 text-sm font-medium">
              {t("till.register")}
              <select className={inputClass} value={register.id} onChange={(e) => setChosen(e.target.value)}>
                {list.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.code} · {r.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          {shift.isError && <ErrorLine error={shift.error} />}
          {/* A closed shift's result stays on screen: the till then has no open shift, so it is kept here. */}
          {closed && <ClosedReport summary={closed} registerName={register.name} />}
          {shift.isSuccess && shift.data === null && (
            <OpenShift registerId={register.id} name={register.name} onOpened={() => setClosed(null)} />
          )}
          {shift.data && !closed && (
            <ShiftDesk
              key={shift.data.shift.id}
              summary={shift.data}
              registerName={register.name}
              hasCard={register.card_account_id !== null}
              onClosed={setClosed}
            />
          )}
        </>
      )}
    </div>
  );
}

/** An open shift: its figures, the sale screen, returns, the offline queue, and closing. */
function ShiftDesk({
  summary,
  registerName,
  hasCard,
  onClosed,
}: {
  summary: ShiftSummary;
  registerName: string;
  hasCard: boolean;
  onClosed: (summary: ShiftSummary) => void;
}) {
  const shiftId = summary.shift.id;
  const queue = useOfflineQueue(shiftId);
  return (
    <>
      <ShiftReport summary={summary} registerName={registerName} />
      <OfflineBanner queue={queue} />
      <SaleScreen shiftId={shiftId} registerName={registerName} queue={queue} />
      <ReturnsPanel shiftId={shiftId} hasCard={hasCard} />
      <CloseShift
        shiftId={shiftId}
        expected={summary.expected_cash}
        onClosed={onClosed}
        queued={queue.items.length}
      />
    </>
  );
}

function SetupRegister({ businessId }: { businessId: string }) {
  const { t, i18n } = useTranslation();
  const accounts = useAccounts(businessId);
  const branches = useBranches(businessId);
  const warehouses = useWarehouses((branches.data ?? []).map((b) => b.id));
  const create = useCreateRegister();
  const [name, setName] = useState("Till 1");
  const [code, setCode] = useState("T1");
  const [warehouseId, setWarehouseId] = useState("");
  const [cashId, setCashId] = useState("");
  const [cardId, setCardId] = useState("");
  const label = (a: { name_en: string; name_ar: string }) => (i18n.language === "ar" ? a.name_ar : a.name_en);
  const cashAccounts = (accounts.data ?? []).filter((a) => a.account_type === "cash" && !a.is_group);
  const bankAccounts = (accounts.data ?? []).filter((a) => a.account_type === "bank" && !a.is_group);
  const warehouseList = warehouses.data ?? [];
  const warehouse = warehouseList.find((w) => w.id === (warehouseId || warehouseList[0]?.id));
  const cash = cashId || cashAccounts[0]?.id || "";

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!warehouse || !cash) return;
    create.mutate({
      business_id: businessId,
      branch_id: warehouse.branch_id,
      warehouse_id: warehouse.id,
      code: code.trim(),
      name: name.trim(),
      cash_account_id: cash,
      card_account_id: cardId || null,
    });
  }

  return (
    <section aria-label={t("till.setup.title")} className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("till.setup.title")}</h2>
        <p className="text-sm text-muted-foreground">{t("till.setup.hint")}</p>
      </div>
      <form
        onSubmit={submit}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.setup.name")}
          <input className={cn(inputClass, "w-44")} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.setup.code")}
          <input className={cn(inputClass, "w-28")} value={code} onChange={(e) => setCode(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.setup.warehouse")}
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
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.setup.cashAccount")}
          <select className={cn(inputClass, "w-52")} value={cash} onChange={(e) => setCashId(e.target.value)}>
            {cashAccounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.code} · {label(a)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.setup.cardAccount")}
          <select
            className={cn(inputClass, "w-52")}
            value={cardId}
            onChange={(e) => setCardId(e.target.value)}
          >
            <option value="">{t("till.setup.noCard")}</option>
            {bankAccounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.code} · {label(a)}
              </option>
            ))}
          </select>
        </label>
        <Button
          type="submit"
          disabled={create.isPending || !warehouse || !cash || !name.trim() || !code.trim()}
        >
          {t("till.setup.create")}
        </Button>
        {create.isError && <ErrorLine error={create.error} />}
      </form>
    </section>
  );
}

function OpenShift({
  registerId,
  name,
  onOpened,
}: {
  registerId: string;
  name: string;
  onOpened: () => void;
}) {
  const { t } = useTranslation();
  const open = useOpenShift();
  const [float, setFloat] = useState("");
  return (
    <section aria-label={t("till.open.title")} className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">
          {t("till.open.title", { name })}
        </h2>
        <p className="text-sm text-muted-foreground">{t("till.open.hint")}</p>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          open.mutate({ registerId, openingFloat: float }, { onSuccess: onOpened });
        }}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.open.float")}
          <input
            inputMode="decimal"
            className={cn(inputClass, "w-40 tabular-nums")}
            value={float}
            placeholder="0"
            onChange={(e) => setFloat(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={open.isPending}>
          {t("till.open.button")}
        </Button>
        {open.isError && <ErrorLine error={open.error} />}
      </form>
    </section>
  );
}

/** The running figures of the open shift: the X report. It refreshes after every sale. */
function ShiftReport({ summary, registerName }: { summary: ShiftSummary; registerName: string }) {
  const { t, i18n } = useTranslation();
  const opened = new Intl.DateTimeFormat(i18n.language, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Dubai",
  }).format(new Date(summary.shift.opened_at));
  const cells: [string, string][] = [
    ["sales", String(summary.sales)],
    ["total", money(summary.total)],
    ["cash", money(summary.cash)],
    ["card", money(summary.card)],
    ["changeGiven", money(summary.change_given)],
    ["refunded", money(summary.refunded_cash)],
    ["expectedCash", money(summary.expected_cash)],
  ];
  return (
    <section aria-label={t("till.xreport")} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("till.xreport")}</h2>
        <span className="text-sm text-muted-foreground">
          {registerName} · {t("till.shift.opened", { when: opened })}
        </span>
      </div>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,9.5rem),1fr))] gap-3">
        {cells.map(([key, value]) => (
          <div key={key} className="rounded-2xl border-[1.5px] bg-card px-4 py-2.5" data-testid={`x-${key}`}>
            <div className="text-xs font-semibold text-muted-foreground">{t(`till.shift.${key}`)}</div>
            <div className="mt-0.5 text-lg font-bold tabular-nums">{value}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

/** The result of closing a shift: what the drawer should hold, what was counted, and the difference. */
function ClosedReport({ summary, registerName }: { summary: ShiftSummary; registerName: string }) {
  const { t } = useTranslation();
  const { current } = useBusiness();
  const diff = summary.shift.difference ?? null;
  const short = diff !== null && diff.startsWith("-") && Number(diff) !== 0;
  return (
    <section
      aria-label={t("till.close.done")}
      className="rounded-[1.25rem] border-[1.5px] bg-card p-4"
      role="status"
    >
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("till.close.done")}</h2>
      <p className="mt-1">
        {t("till.close.expected")}: <strong className="tabular-nums">{money(summary.expected_cash)}</strong> ·{" "}
        {t("till.close.counted")}:{" "}
        <strong className="tabular-nums">{money(summary.shift.counted_cash ?? "0")}</strong>
      </p>
      <p className={cn("mt-1 font-bold", short && "text-destructive")}>
        {diff === null || Number(diff) === 0
          ? t("till.close.exact")
          : short
            ? t("till.close.short", { amount: money(diff.replace("-", "")) })
            : t("till.close.over", { amount: money(diff) })}
      </p>
      <Button className="mt-3" variant="outline" onClick={() => window.print()}>
        {t("till.slip.printZ")}
      </Button>
      <ZReportSlip business={current} registerName={registerName} summary={summary} />
    </section>
  );
}

function CloseShift({
  shiftId,
  expected,
  onClosed,
  queued,
}: {
  shiftId: string;
  expected: string;
  onClosed: (summary: ShiftSummary) => void;
  queued: number;
}) {
  const { t } = useTranslation();
  const close = useCloseShift(shiftId);
  const [counted, setCounted] = useState("");
  const [open, setOpen] = useState(false);

  return (
    <section aria-label={t("till.close.title")} className="flex flex-col gap-3">
      {!open ? (
        <div>
          <Button variant="outline" disabled={queued > 0} onClick={() => setOpen(true)}>
            {t("till.close.start")}
          </Button>
          {queued > 0 && (
            <p className="mt-1 text-sm text-muted-foreground">
              {t("till.offline.blocksClose", { count: queued })}
            </p>
          )}
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            close.mutate(counted, { onSuccess: onClosed });
          }}
          className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
        >
          <div>
            <h2 className="font-display text-xl font-semibold tracking-tight">{t("till.close.title")}</h2>
            <p className="text-sm text-muted-foreground">
              {t("till.close.expected")}: <span className="tabular-nums">{money(expected)}</span>.{" "}
              {t("till.close.hint")}
            </p>
          </div>
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("till.close.counted")}
            <input
              inputMode="decimal"
              className={cn(inputClass, "w-40 tabular-nums")}
              value={counted}
              onChange={(e) => setCounted(e.target.value)}
            />
          </label>
          <Button type="submit" disabled={close.isPending || counted.trim() === ""}>
            {t("till.close.button")}
          </Button>
          <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
            {t("till.close.cancel")}
          </Button>
          {close.isError && <ErrorLine error={close.error} />}
        </form>
      )}
    </section>
  );
}
