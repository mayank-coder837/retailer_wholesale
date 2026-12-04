import { Link, useNavigate, useParams } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money, useAccounts } from "@/routes/accounts/queries";
import { errorCode } from "@/routes/catalog/queries";
import { monthName } from "@/routes/people/month";
import {
  downloadSif,
  useCancelRun,
  useDeleteRun,
  usePayRun,
  usePayrollRun,
  usePostRun,
  useUpdateLine,
  type PayrollLine,
} from "@/routes/people/queries";
import { parseScaled } from "@/routes/pos/pos-math";
import { useBusiness } from "@/shell/use-business";

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {t(`payroll.errors.${errorCode(error)}`, { defaultValue: t("payroll.errors.generic") })}
    </p>
  );
}

/** "3000.0000" as "3000" for a text box. */
function plain(v: string): string {
  return v.includes(".") ? v.replace(/\.?0+$/, "") : v;
}

function NumberCell({
  label,
  value,
  scale,
  disabled,
  onCommit,
}: {
  label: string;
  value: string;
  scale: number;
  disabled: boolean;
  onCommit: (v: string) => void;
}) {
  const [text, setText] = useState<string | null>(null);
  // A zero shows as an empty box (with a 0 hint), so typing an amount does not land after a "0".
  const shown = text ?? (Number(value) === 0 ? "" : plain(value));
  const valid = shown.trim() === "" || parseScaled(shown, scale) !== null;
  return (
    <input
      inputMode="decimal"
      aria-label={label}
      aria-invalid={!valid || undefined}
      disabled={disabled}
      placeholder="0"
      className={cn(inputClass, "h-9 w-24 text-end tabular-nums")}
      value={shown}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => {
        if (text !== null && valid && plain(text.trim() || "0") !== plain(value))
          onCommit(text.trim() || "0");
        setText(null);
      }}
    />
  );
}

function LineRow({ line, runId, editable }: { line: PayrollLine; runId: string; editable: boolean }) {
  const { t, i18n } = useTranslation();
  const update = useUpdateLine(runId);
  const name = i18n.language === "ar" ? line.name_ar : line.name_en;
  const fixed = Number(line.basic) + Number(line.housing) + Number(line.transport) + Number(line.other);
  const patch = (body: Parameters<typeof update.mutate>[0]["body"]) =>
    update.mutate({ lineId: line.id, body });
  return (
    <tr className="border-t align-top" data-testid={`line-${line.employee_code}`}>
      <th scope="row" className="px-4 py-2 text-start font-semibold">
        {name}
        <span className="block text-xs font-normal text-muted-foreground">{line.employee_code}</span>
        {update.isError && <ErrorLine error={update.error} />}
      </th>
      <td className="px-2 py-2 text-end tabular-nums">{money(String(fixed))}</td>
      <td className="px-2 py-2 text-end">
        <NumberCell
          label={t("payroll.line.additionsFor", { name })}
          value={line.additions}
          scale={4}
          disabled={!editable}
          onCommit={(v) => patch({ additions: v })}
        />
      </td>
      <td className="px-2 py-2 text-end">
        <NumberCell
          label={t("payroll.line.unpaidFor", { name })}
          value={line.unpaid_days}
          scale={2}
          disabled={!editable}
          onCommit={(v) => patch({ unpaid_days: v })}
        />
      </td>
      <td className="px-2 py-2 text-end tabular-nums">{money(line.unpaid_deduction)}</td>
      <td className="px-2 py-2 text-end">
        <NumberCell
          label={t("payroll.line.advanceFor", { name })}
          value={line.advance_recovery}
          scale={4}
          disabled={!editable}
          onCommit={(v) => patch({ advance_recovery: v })}
        />
      </td>
      <td className="px-4 py-2 text-end font-semibold tabular-nums">{money(line.net)}</td>
    </tr>
  );
}

function Reason({
  label,
  pending,
  onConfirm,
  onCancel,
}: {
  label: string;
  pending: boolean;
  onConfirm: (reason: string) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (reason.trim()) onConfirm(reason.trim());
      }}
    >
      <label className="flex flex-col gap-1 text-sm font-medium">
        {t("payroll.reason")}
        <input
          className={cn(inputClass, "w-72")}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <Button type="submit" variant="outline" disabled={!reason.trim() || pending}>
        {label}
      </Button>
      <Button type="button" variant="ghost" onClick={onCancel}>
        {t("payroll.close")}
      </Button>
    </form>
  );
}

/** One month's payroll: the lines to check, then post, pay, and the bank file. */
export function PayrollRunPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const navigate = useNavigate();
  const { runId } = useParams({ strict: false }) as { runId: string };
  const { current } = useBusiness();
  const query = usePayrollRun(runId);
  const accounts = useAccounts(current?.id);
  const post = usePostRun(runId);
  const pay = usePayRun(runId);
  const cancel = useCancelRun(runId);
  const remove = useDeleteRun(runId);
  const [account, setAccount] = useState("");
  const [asking, setAsking] = useState(false);
  const [sifError, setSifError] = useState<unknown>(null);
  const run = query.data;
  const paying = (accounts.data ?? []).filter(
    (a) => (a.account_type === "cash" || a.account_type === "bank") && !a.is_group,
  );
  const chosen = account || paying[0]?.id || "";
  const label = (a: { name_en: string; name_ar: string }) => (i18n.language === "ar" ? a.name_ar : a.name_en);

  return (
    <div className="flex max-w-6xl flex-col gap-6">
      <Link to="/payroll" className="text-sm text-muted-foreground underline-offset-2 hover:underline">
        ← {t("payroll.title")}
      </Link>
      {query.isError && <ErrorLine error={query.error} />}
      {run && (
        <>
          <header>
            <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
              {t("payroll.runTitle", { month: monthName(i18n.language, run.year, run.month) })}
            </h1>
            <p className="mt-1 text-muted-foreground">
              {t(`payroll.status.${run.status}`)}
              {run.paid_on ? ` · ${t("payroll.paidOn", { date: run.paid_on })}` : ""}
              {run.cancel_reason ? ` · ${run.cancel_reason}` : ""}
            </p>
          </header>

          <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
            <table className="w-full min-w-[46rem] border-collapse text-sm">
              <thead>
                <tr className="bg-muted text-xs text-muted-foreground">
                  <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                    {t("payroll.line.employee")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("payroll.line.fixed")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("payroll.line.additions")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("payroll.line.unpaid")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("payroll.line.deduction")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("payroll.line.advance")}
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-end font-semibold">
                    {t("payroll.line.net")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {run.lines.map((l) => (
                  <LineRow key={l.id} line={l} runId={run.id} editable={run.status === "draft"} />
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t-2 font-bold">
                  <th scope="row" className="px-4 py-2.5 text-start" colSpan={5}>
                    {t("payroll.totals")}
                  </th>
                  <td className="px-2 py-2.5 text-end tabular-nums">{money(run.total_recovery)}</td>
                  <td className="px-4 py-2.5 text-end tabular-nums" data-testid="total-net">
                    {money(run.total_net)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p className="text-sm text-muted-foreground">
            {t("payroll.gratuityNote", { amount: money(run.total_gratuity) })}
          </p>

          <section aria-label={t("payroll.actions")} className="flex flex-col gap-3">
            {run.status === "draft" && (
              <div className="flex flex-wrap gap-2">
                <Button disabled={post.isPending} onClick={() => post.mutate()}>
                  {t("payroll.post")}
                </Button>
                <Button
                  variant="outline"
                  disabled={remove.isPending}
                  onClick={() =>
                    remove.mutate(undefined, { onSuccess: () => void navigate({ to: "/payroll" }) })
                  }
                >
                  {t("payroll.delete")}
                </Button>
              </div>
            )}
            {run.status === "posted" && !asking && (
              <>
                <div className="flex flex-wrap items-end gap-3">
                  <label className="flex flex-col gap-1 text-sm font-medium">
                    {t("payroll.payFrom")}
                    <select
                      className={cn(inputClass, "w-64")}
                      value={chosen}
                      onChange={(e) => setAccount(e.target.value)}
                    >
                      {paying.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.code} · {label(a)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <Button
                    disabled={!chosen || pay.isPending}
                    onClick={() => pay.mutate({ accountId: chosen })}
                  >
                    {t("payroll.pay")}
                  </Button>
                  <Button variant="outline" onClick={() => setAsking(true)}>
                    {t("payroll.cancelRun")}
                  </Button>
                </div>
              </>
            )}
            {run.status === "paid" && !asking && (
              <div>
                <Button variant="outline" onClick={() => setAsking(true)}>
                  {t("payroll.cancelPayment")}
                </Button>
              </div>
            )}
            {asking && (
              <Reason
                label={t(run.status === "paid" ? "payroll.cancelPayment" : "payroll.cancelRun")}
                pending={cancel.isPending}
                onCancel={() => setAsking(false)}
                onConfirm={(reason) =>
                  cancel.mutate(
                    { reason, payment: run.status === "paid" },
                    { onSuccess: () => setAsking(false) },
                  )
                }
              />
            )}
            {(run.status === "posted" || run.status === "paid") && (
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  variant="outline"
                  onClick={() => {
                    setSifError(null);
                    downloadSif(api, run.id).catch(setSifError);
                  }}
                >
                  {t("payroll.sif")}
                </Button>
                <span className="text-xs text-muted-foreground">{t("payroll.sifHint")}</span>
              </div>
            )}
            {[post, pay, cancel, remove].map((m, i) => m.isError && <ErrorLine key={i} error={m.error} />)}
            {sifError !== null && <ErrorLine error={sifError} />}
          </section>
        </>
      )}
    </div>
  );
}
