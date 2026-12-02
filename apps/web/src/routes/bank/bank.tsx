import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money } from "@/routes/accounts/queries";
import {
  normAmount,
  useAutoMatch,
  useBankAccounts,
  useImportStatement,
  useMatchLine,
  useReconciliation,
  useStatement,
  useStatements,
  useUnmatchLine,
  useUnmatchedBookLines,
  type BookLine,
  type StatementLine,
} from "@/routes/bank/queries";
import { errorCode } from "@/routes/catalog/queries";
import { useBusiness } from "@/shell/use-business";

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {t(`bank.errors.${errorCode(error)}`, { defaultValue: t("bank.errors.generic") })}
    </p>
  );
}

/**
 * Bank matching (P2.3): bring in a bank statement, match each line to what is in the books, and see whether the
 * bank balance and the books agree. Money in the bank is positive; out is negative.
 */
export function BankPage() {
  const { t, i18n } = useTranslation();
  const { current } = useBusiness();
  const bankAccounts = useBankAccounts(current?.id);
  const [chosenAccount, setChosenAccount] = useState("");
  const accountList = bankAccounts.data ?? [];
  const accountId = chosenAccount || accountList[0]?.id;
  const name = (a: { name_en: string; name_ar: string }) => (i18n.language === "ar" ? a.name_ar : a.name_en);

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("bank.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("bank.intro")}</p>
      </header>

      {bankAccounts.data && accountList.length === 0 && (
        <p className="rounded-[1.25rem] border-[1.5px] bg-card p-5 text-muted-foreground">
          {t("bank.noAccounts")}
        </p>
      )}
      {accountList.length > 0 && (
        <label className="flex max-w-sm flex-col gap-1 text-sm font-medium">
          {t("bank.account")}
          <select className={inputClass} value={accountId} onChange={(e) => setChosenAccount(e.target.value)}>
            {accountList.map((a) => (
              <option key={a.id} value={a.id}>
                {a.code} · {name(a)}
              </option>
            ))}
          </select>
        </label>
      )}

      {accountId && current && (
        <>
          <Summary businessId={current.id} accountId={accountId} />
          <ImportForm businessId={current.id} accountId={accountId} />
          <Statements businessId={current.id} accountId={accountId} />
        </>
      )}
    </div>
  );
}

function Summary({ businessId, accountId }: { businessId: string; accountId: string }) {
  const { t } = useTranslation();
  const rec = useReconciliation(businessId, accountId);
  if (rec.isPending) return <p>{t("common.loading")}</p>;
  if (rec.isError) return <ErrorLine error={rec.error} />;
  const r = rec.data;
  const cells: [string, string | null][] = [
    ["statementClosing", r.statement_closing],
    ["bookBalance", r.book_balance],
    ["adjustedBank", r.adjusted_bank],
    ["adjustedBook", r.adjusted_book],
    ["difference", r.difference],
  ];
  return (
    <section aria-label={t("bank.reconciliation")} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("bank.reconciliation")}</h2>
        <span
          className={cn(
            "rounded-full px-3 py-1 text-xs font-bold",
            r.reconciled ? "bg-success/15 text-success" : "bg-accent-soft text-accent-foreground",
          )}
        >
          {r.reconciled ? t("bank.reconciled") : t("bank.notReconciled")}
        </span>
      </div>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,11rem),1fr))] gap-3">
        {cells.map(([key, value]) => (
          <div key={key} className="rounded-2xl border-[1.5px] bg-card px-4 py-3" data-testid={`rec-${key}`}>
            <div className="text-xs font-semibold text-muted-foreground">{t(`bank.${key}`)}</div>
            <div className="mt-1 text-xl font-bold tabular-nums">{value === null ? "—" : money(value)}</div>
          </div>
        ))}
      </div>
      <p className="text-sm text-muted-foreground">
        {t("bank.unmatchedNote", {
          bank: money(r.unmatched_statement_total),
          books: money(r.unmatched_book_total),
        })}
      </p>
    </section>
  );
}

function ImportForm({ businessId, accountId }: { businessId: string; accountId: string }) {
  const { t } = useTranslation();
  const upload = useImportStatement();
  const [file, setFile] = useState<File | null>(null);
  const [opening, setOpening] = useState("");
  const [closing, setClosing] = useState("");

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    upload.mutate({ businessId, accountId, file, opening, closing });
  }

  return (
    <section aria-label={t("bank.import")} className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("bank.import")}</h2>
        <p className="text-sm text-muted-foreground">{t("bank.importHint")}</p>
      </div>
      <form
        onSubmit={submit}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("bank.file")}
          <input
            type="file"
            accept=".csv,.xlsx,.xls"
            className="text-sm"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("bank.opening")}
          <input
            className={cn(inputClass, "w-36")}
            inputMode="decimal"
            value={opening}
            onChange={(e) => setOpening(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("bank.closing")}
          <input
            className={cn(inputClass, "w-36")}
            inputMode="decimal"
            value={closing}
            onChange={(e) => setClosing(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={!file || upload.isPending}>
          {t("bank.importButton")}
        </Button>
      </form>
      {upload.isSuccess && (
        <p role="status" className="rounded-2xl bg-success/10 px-4 py-3">
          {t("bank.imported", {
            lines: upload.data.lines,
            duplicates: upload.data.duplicates_skipped,
            matched: upload.data.auto_matched,
          })}
        </p>
      )}
      {upload.isError && <ErrorLine error={upload.error} />}
    </section>
  );
}

function Statements({ businessId, accountId }: { businessId: string; accountId: string }) {
  const { t } = useTranslation();
  const statements = useStatements(businessId, accountId);
  const [picked, setPicked] = useState("");
  const list = statements.data ?? [];
  const statementId = picked || list[0]?.id;

  return (
    <section aria-label={t("bank.statements")} className="flex flex-col gap-3">
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("bank.statements")}</h2>
      {statements.data && list.length === 0 && (
        <p className="text-muted-foreground">{t("bank.noStatements")}</p>
      )}
      {list.length > 0 && (
        <div role="group" aria-label={t("bank.statements")} className="flex flex-wrap gap-1.5">
          {list.map((s) => (
            <Button
              key={s.id}
              size="sm"
              variant={s.id === statementId ? "default" : "outline"}
              aria-pressed={s.id === statementId}
              onClick={() => setPicked(s.id)}
            >
              {s.filename} · {s.date_from} → {s.date_to}
            </Button>
          ))}
        </div>
      )}
      {statementId && (
        <StatementLines
          key={statementId}
          statementId={statementId}
          businessId={businessId}
          accountId={accountId}
        />
      )}
    </section>
  );
}

function StatementLines({
  statementId,
  businessId,
  accountId,
}: {
  statementId: string;
  businessId: string;
  accountId: string;
}) {
  const { t } = useTranslation();
  const statement = useStatement(statementId);
  const bookLines = useUnmatchedBookLines(businessId, accountId);
  const auto = useAutoMatch(statementId);
  const unmatch = useUnmatchLine();

  if (statement.isPending) return <p>{t("common.loading")}</p>;
  if (statement.isError) return <ErrorLine error={statement.error} />;
  const lines = statement.data.lines;
  const open = lines.filter((l) => !l.matched_line_id).length;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm text-muted-foreground">{t("bank.openLines", { count: open })}</p>
        <Button
          size="sm"
          variant="outline"
          disabled={auto.isPending || open === 0}
          onClick={() => auto.mutate()}
        >
          {t("bank.autoMatch")}
        </Button>
        {auto.isSuccess && (
          <span role="status" className="text-sm">
            {t("bank.autoMatched", { count: auto.data.matched })}
          </span>
        )}
      </div>
      {auto.isError && <ErrorLine error={auto.error} />}
      {unmatch.isError && <ErrorLine error={unmatch.error} />}
      <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
        <table className="w-full min-w-[40rem] border-collapse text-sm">
          <thead>
            <tr className="bg-muted text-xs text-muted-foreground">
              <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                {t("bank.date")}
              </th>
              <th scope="col" className="px-3 py-2.5 text-start font-semibold">
                {t("bank.line")}
              </th>
              <th scope="col" className="px-3 py-2.5 text-end font-semibold">
                {t("bank.amount")}
              </th>
              <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                {t("bank.match")}
              </th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => (
              <LineRow
                key={l.id}
                line={l}
                candidates={bookLines.data ?? []}
                onUnmatch={() => unmatch.mutate(l.id)}
              />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function LineRow({
  line,
  candidates,
  onUnmatch,
}: {
  line: StatementLine;
  candidates: BookLine[];
  onUnmatch: () => void;
}) {
  const { t } = useTranslation();
  const match = useMatchLine();
  const [bookLineId, setBookLineId] = useState("");
  // Only a book line of the same amount can be matched; the API refuses a different one.
  const same = candidates.filter((b) => normAmount(b.amount) === normAmount(line.amount));
  const chosen = bookLineId || same[0]?.line_id || "";
  const matched = !!line.matched_line_id;

  return (
    <tr className="border-t align-top" data-testid={`line-${line.id}`}>
      <td className="px-4 py-2.5 tabular-nums">{line.line_date}</td>
      <td className="px-3 py-2.5">
        {line.description ?? "—"}
        {line.reference && <span className="block text-xs text-muted-foreground">{line.reference}</span>}
      </td>
      <td
        className={cn(
          "px-3 py-2.5 text-end font-bold tabular-nums",
          line.amount.startsWith("-") ? "text-destructive" : "text-success",
        )}
      >
        {money(line.amount)}
      </td>
      <td className="px-4 py-2.5">
        {matched ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-success/15 px-2.5 py-0.5 text-xs font-bold text-success">
              {t("bank.matched")}
            </span>
            <Button size="sm" variant="ghost" onClick={onUnmatch}>
              {t("bank.unmatch")}
            </Button>
          </div>
        ) : same.length === 0 ? (
          <span className="text-muted-foreground">{t("bank.nothingToMatch")}</span>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <select
              className={cn(inputClass, "h-9 w-56")}
              aria-label={t("bank.matchWith", { date: line.line_date })}
              value={chosen}
              onChange={(e) => setBookLineId(e.target.value)}
            >
              {same.map((b) => (
                <option key={b.line_id} value={b.line_id}>
                  {b.entry_date} · {b.number ?? b.narration ?? "—"}
                </option>
              ))}
            </select>
            <Button
              size="sm"
              disabled={match.isPending}
              onClick={() => match.mutate({ lineId: line.id, bookLineId: chosen })}
            >
              {t("bank.matchButton")}
            </Button>
            {match.isError && <ErrorLine error={match.error} />}
          </div>
        )}
      </td>
    </tr>
  );
}
