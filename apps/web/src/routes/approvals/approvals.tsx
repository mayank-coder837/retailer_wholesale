import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  RULE_DOC_TYPES,
  documentPath,
  useApprovalRequests,
  useApprovalRules,
  useDecide,
  useDeleteRule,
  usePutRule,
  type ApprovalRequest,
} from "@/routes/approvals/queries";
import { money } from "@/routes/accounts/queries";
import { errorCode } from "@/routes/catalog/queries";
import { useBusiness } from "@/shell/use-business";

const FILTERS = ["pending", "approved", "rejected", "all"] as const;
type Filter = (typeof FILTERS)[number];

/**
 * Approvals (P2.4): documents waiting for a manager, with approve and reject, and the rules that decide which
 * documents wait (a total above a threshold). Who may answer is decided by the API from the document's own
 * `approve` permission; a person without it sees their own requests only.
 */
export function ApprovalsPage() {
  const { t } = useTranslation();
  const { current } = useBusiness();
  const [filter, setFilter] = useState<Filter>("pending");
  const requests = useApprovalRequests(current?.id, filter === "all" ? null : filter);

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("approvals.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("approvals.intro")}</p>
      </header>

      <section aria-label={t("approvals.inbox")} className="flex flex-col gap-3">
        <div role="group" aria-label={t("approvals.filter")} className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <Button
              key={f}
              size="sm"
              variant={filter === f ? "default" : "outline"}
              aria-pressed={filter === f}
              onClick={() => setFilter(f)}
            >
              {t(`approvals.filters.${f}`)}
            </Button>
          ))}
        </div>
        {requests.isPending && <p>{t("common.loading")}</p>}
        {requests.isError && <ErrorLine error={requests.error} />}
        {requests.data && requests.data.length === 0 && (
          <p className="rounded-[1.25rem] border-[1.5px] bg-card p-5 text-muted-foreground">
            {t(`approvals.none.${filter}`)}
          </p>
        )}
        <ul className="flex list-none flex-col gap-3 p-0">
          {(requests.data ?? []).map((r) => (
            <RequestCard key={r.id} request={r} />
          ))}
        </ul>
      </section>

      <RulesSection businessId={current?.id} />
    </div>
  );
}

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {t(`approvals.errors.${errorCode(error)}`, { defaultValue: t("approvals.errors.generic") })}
    </p>
  );
}

function RequestCard({ request }: { request: ApprovalRequest }) {
  const { t, i18n } = useTranslation();
  const decide = useDecide();
  const [reason, setReason] = useState("");
  const docLabel = t(`approvals.docTypes.${request.doc_type}`, { defaultValue: request.doc_type });
  const path = documentPath(request.doc_type, request.document_id);
  const asked = new Intl.DateTimeFormat(i18n.language, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Dubai",
  }).format(new Date(request.created_at));
  const pending = request.status === "pending";

  return (
    <li
      className="flex flex-col gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-[clamp(1rem,1.6vw,1.4rem)]"
      data-testid={`request-${request.id}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-base font-bold">
            {path ? (
              <Link to={path} className="underline-offset-2 hover:underline">
                {docLabel}
              </Link>
            ) : (
              docLabel
            )}
          </h2>
          <p className="text-sm text-muted-foreground">{t("approvals.asked", { when: asked })}</p>
        </div>
        <div className="text-end">
          <p className="text-lg font-bold tabular-nums">AED {money(request.doc_total)}</p>
          <span
            className={cn(
              "inline-block rounded-full px-2.5 py-0.5 text-xs font-bold",
              request.status === "approved" && "bg-success/15 text-success",
              request.status === "rejected" && "bg-destructive/15 text-destructive",
              pending && "bg-accent-soft text-accent-foreground",
            )}
          >
            {t(`approvals.statuses.${request.status}`)}
          </span>
        </div>
      </div>
      {request.decision_reason && (
        <p className="text-sm">
          <span className="text-muted-foreground">{t("approvals.reason")}: </span>
          {request.decision_reason}
        </p>
      )}
      {pending && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex min-w-[min(100%,14rem)] flex-1 flex-col gap-1 text-sm font-medium">
            {t("approvals.reasonLabel")}
            <input
              className={inputClass}
              value={reason}
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <Button
            disabled={decide.isPending}
            onClick={() => decide.mutate({ id: request.id, approve: true, reason })}
          >
            {t("approvals.approve")}
          </Button>
          <Button
            variant="outline"
            disabled={decide.isPending}
            onClick={() => decide.mutate({ id: request.id, approve: false, reason })}
          >
            {t("approvals.reject")}
          </Button>
        </div>
      )}
      {decide.isError && <ErrorLine error={decide.error} />}
    </li>
  );
}

function RulesSection({ businessId }: { businessId: string | undefined }) {
  const { t } = useTranslation();
  const rules = useApprovalRules(businessId);
  const put = usePutRule();
  const remove = useDeleteRule();
  const [docType, setDocType] = useState<string>(RULE_DOC_TYPES[0]);
  const [threshold, setThreshold] = useState("");
  const [self, setSelf] = useState(false);

  function save(e: FormEvent) {
    e.preventDefault();
    if (!businessId || threshold.trim() === "") return;
    put.mutate(
      {
        business_id: businessId,
        doc_type: docType,
        threshold: threshold.trim(),
        allow_self_approval: self,
        active: true,
      },
      { onSuccess: () => setThreshold("") },
    );
  }

  return (
    <section aria-label={t("approvals.rules")} className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("approvals.rules")}</h2>
        <p className="text-sm text-muted-foreground">{t("approvals.rulesIntro")}</p>
      </div>
      {rules.isError && <ErrorLine error={rules.error} />}
      {rules.data && rules.data.length === 0 && (
        <p className="text-muted-foreground">{t("approvals.noRules")}</p>
      )}
      <ul className="flex list-none flex-col gap-2 p-0">
        {(rules.data ?? []).map((r) => (
          <li
            key={r.id}
            className="flex flex-wrap items-center gap-3 rounded-2xl border-[1.5px] bg-card px-4 py-3"
          >
            <span className="min-w-0 flex-1 font-semibold">
              {t(`approvals.docTypes.${r.doc_type}`, { defaultValue: r.doc_type })}
            </span>
            <span className="tabular-nums">{t("approvals.above", { amount: money(r.threshold) })}</span>
            <span className="text-sm text-muted-foreground">
              {r.allow_self_approval ? t("approvals.selfOk") : t("approvals.selfNo")}
            </span>
            <Button
              size="sm"
              variant="outline"
              disabled={remove.isPending}
              onClick={() => remove.mutate(r.id)}
              aria-label={t("approvals.removeRule", {
                type: t(`approvals.docTypes.${r.doc_type}`, { defaultValue: r.doc_type }),
              })}
            >
              {t("approvals.remove")}
            </Button>
          </li>
        ))}
      </ul>
      <form
        onSubmit={save}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
        aria-label={t("approvals.addRule")}
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("approvals.docType")}
          <select
            className={cn(inputClass, "w-52")}
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
          >
            {RULE_DOC_TYPES.map((d) => (
              <option key={d} value={d}>
                {t(`approvals.docTypes.${d}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("approvals.threshold")}
          <input
            className={cn(inputClass, "w-40")}
            inputMode="decimal"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
            placeholder="10000"
          />
        </label>
        <label className="flex items-center gap-2 pb-2 text-sm font-medium">
          <input type="checkbox" checked={self} onChange={(e) => setSelf(e.target.checked)} />
          {t("approvals.allowSelf")}
        </label>
        <Button type="submit" disabled={put.isPending || threshold.trim() === ""}>
          {t("approvals.saveRule")}
        </Button>
        {put.isError && <ErrorLine error={put.error} />}
      </form>
    </section>
  );
}
