import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money } from "@/routes/accounts/queries";
import { errorCode } from "@/routes/catalog/queries";
import { partyName, useParties } from "@/routes/parties/queries";
import {
  parseStages,
  usePutPolicy,
  useReminderPolicy,
  useReminders,
  useRunReminders,
  useSendNow,
  useSendStatement,
  type ReminderPolicy,
} from "@/routes/reminders/queries";
import { useBusiness } from "@/shell/use-business";

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {t(`reminders.errors.${errorCode(error)}`, { defaultValue: t("reminders.errors.generic") })}
    </p>
  );
}

/**
 * Collection reminders (P2.11): the policy that decides when a customer with overdue invoices is reminded, the
 * automatic run, a reminder to one customer now, and what was sent. Messages are recorded until a WhatsApp or
 * e-mail provider is connected (R27), and the page says so.
 */
export function RemindersPage() {
  const { t } = useTranslation();
  const { current } = useBusiness();
  const policy = useReminderPolicy(current?.id);

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("reminders.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("reminders.intro")}</p>
        <p className="mt-2 inline-block rounded-full bg-accent-soft px-3 py-1 text-xs font-bold text-accent-foreground">
          {t("reminders.recordingNote")}
        </p>
      </header>
      {policy.isError && <ErrorLine error={policy.error} />}
      {policy.data && current && (
        <>
          <PolicyForm key={JSON.stringify(policy.data)} businessId={current.id} policy={policy.data} />
          <RunSection businessId={current.id} />
          <SendOne businessId={current.id} />
          <History businessId={current.id} />
        </>
      )}
    </div>
  );
}

function PolicyForm({ businessId, policy }: { businessId: string; policy: ReminderPolicy }) {
  const { t } = useTranslation();
  const put = usePutPolicy();
  const [enabled, setEnabled] = useState(policy.enabled);
  const [stages, setStages] = useState(policy.stages_days.join(", "));
  const [channel, setChannel] = useState<"whatsapp" | "email">(policy.channel);
  const [language, setLanguage] = useState<"en" | "ar">(policy.language);
  const [minAmount, setMinAmount] = useState(String(Number(policy.min_amount)));
  const days = parseStages(stages);

  function save(e: FormEvent) {
    e.preventDefault();
    if (!days) return;
    put.mutate({
      business_id: businessId,
      enabled,
      stages_days: days,
      channel,
      language,
      min_amount: minAmount.trim() || "0",
    });
  }

  return (
    <section aria-label={t("reminders.policy")} className="flex flex-col gap-3">
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("reminders.policy")}</h2>
      <form
        onSubmit={save}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex items-center gap-2 pb-2 text-sm font-medium">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          {t("reminders.enabled")}
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("reminders.stages")}
          <input
            className={cn(inputClass, "w-44")}
            value={stages}
            onChange={(e) => setStages(e.target.value)}
            aria-invalid={days === null}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("reminders.channel")}
          <select
            className={cn(inputClass, "w-40")}
            value={channel}
            onChange={(e) => setChannel(e.target.value as "whatsapp" | "email")}
          >
            <option value="whatsapp">{t("reminders.channels.whatsapp")}</option>
            <option value="email">{t("reminders.channels.email")}</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("reminders.language")}
          <select
            className={cn(inputClass, "w-36")}
            value={language}
            onChange={(e) => setLanguage(e.target.value as "en" | "ar")}
          >
            <option value="en">{t("reminders.languages.en")}</option>
            <option value="ar">{t("reminders.languages.ar")}</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("reminders.minAmount")}
          <input
            className={cn(inputClass, "w-32")}
            inputMode="decimal"
            value={minAmount}
            onChange={(e) => setMinAmount(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={!days || put.isPending}>
          {t("reminders.save")}
        </Button>
        {!days && <p className="basis-full text-sm text-destructive">{t("reminders.stagesHint")}</p>}
        {put.isSuccess && (
          <p role="status" className="basis-full text-sm">
            {t("reminders.saved")}
          </p>
        )}
        {put.isError && <ErrorLine error={put.error} />}
      </form>
    </section>
  );
}

function RunSection({ businessId }: { businessId: string }) {
  const { t } = useTranslation();
  const run = useRunReminders();
  return (
    <section aria-label={t("reminders.run")} className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("reminders.run")}</h2>
        <p className="text-sm text-muted-foreground">{t("reminders.runHint")}</p>
      </div>
      <div>
        <Button onClick={() => run.mutate(businessId)} disabled={run.isPending}>
          {t("reminders.runNow")}
        </Button>
      </div>
      {run.isSuccess && (
        <p role="status" className="rounded-2xl bg-success/10 px-4 py-3">
          {t("reminders.runResult", {
            sent: run.data.sent,
            already: run.data.already_reminded,
            notDue: run.data.not_due_yet,
            skipped: run.data.skipped,
            failed: run.data.failed,
          })}
        </p>
      )}
      {run.isError && <ErrorLine error={run.error} />}
    </section>
  );
}

function SendOne({ businessId }: { businessId: string }) {
  const { t, i18n } = useTranslation();
  const customers = useParties("", "customer");
  const send = useSendNow();
  const statement = useSendStatement();
  const [partyId, setPartyId] = useState("");
  const list = customers.data ?? [];
  const chosen = partyId || list[0]?.id || "";

  return (
    <section aria-label={t("reminders.sendOne")} className="flex flex-col gap-3">
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("reminders.sendOne")}</h2>
      <div className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4">
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("reminders.customer")}
          <select
            className={cn(inputClass, "w-64")}
            value={chosen}
            onChange={(e) => setPartyId(e.target.value)}
          >
            {list.map((p) => (
              <option key={p.id} value={p.id}>
                {partyName(p, i18n.language)}
              </option>
            ))}
          </select>
        </label>
        <Button
          disabled={!chosen || send.isPending}
          onClick={() => send.mutate({ businessId, partyId: chosen })}
        >
          {t("reminders.sendNow")}
        </Button>
        <Button
          variant="outline"
          disabled={!chosen || statement.isPending}
          onClick={() => statement.mutate({ businessId, partyId: chosen })}
        >
          {t("reminders.sendStatement")}
        </Button>
        {statement.isSuccess && (
          <p role="status" className="basis-full text-sm">
            {t("reminders.statementSent", { amount: money(statement.data.overdue_total) })}
          </p>
        )}
        {statement.isError && <ErrorLine error={statement.error} />}
        {send.isSuccess && (
          <p role="status" className="basis-full text-sm">
            {t("reminders.sentTo", { amount: money(send.data.overdue_total) })}
          </p>
        )}
        {send.isError && <ErrorLine error={send.error} />}
      </div>
    </section>
  );
}

function History({ businessId }: { businessId: string }) {
  const { t, i18n } = useTranslation();
  const reminders = useReminders(businessId);
  const customers = useParties("", "customer");
  const names = new Map((customers.data ?? []).map((p) => [p.id, partyName(p, i18n.language)]));
  const when = (iso: string) =>
    new Intl.DateTimeFormat(i18n.language, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: "Asia/Dubai",
    }).format(new Date(iso));

  return (
    <section aria-label={t("reminders.history")} className="flex flex-col gap-3">
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("reminders.history")}</h2>
      {reminders.isError && <ErrorLine error={reminders.error} />}
      {reminders.data && reminders.data.length === 0 && (
        <p className="text-muted-foreground">{t("reminders.noHistory")}</p>
      )}
      <ul className="flex list-none flex-col gap-2 p-0">
        {(reminders.data ?? []).map((r) => (
          <li
            key={r.id}
            className="flex flex-col gap-1.5 rounded-2xl border-[1.5px] bg-card px-4 py-3"
            data-testid={`reminder-${r.id}`}
          >
            <div className="flex flex-wrap items-center gap-3">
              <strong className="min-w-0 flex-1">
                {names.get(r.party_id) ?? t("reminders.customerUnknown")}
              </strong>
              <span className="tabular-nums">AED {money(r.overdue_total)}</span>
              <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-bold text-accent-foreground">
                {t(`reminders.statuses.${r.status}`, { defaultValue: r.status })}
              </span>
            </div>
            <p className="text-xs text-muted-foreground">
              {t(`reminders.channels.${r.channel}`, { defaultValue: r.channel })} ·{" "}
              {r.kind === "statement"
                ? t("reminders.statementKind")
                : r.automatic
                  ? t("reminders.automatic")
                  : t("reminders.manual")}{" "}
              · {when(r.sent_at ?? r.created_at)}
            </p>
            <p className="whitespace-pre-line text-sm">{r.body}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
