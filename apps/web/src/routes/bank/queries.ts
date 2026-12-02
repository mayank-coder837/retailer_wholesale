import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { useAccounts } from "@/routes/accounts/queries";
import { unwrap } from "@/routes/catalog/queries";

export type BankStatement = components["schemas"]["StatementOut"];
export type StatementDetail = components["schemas"]["StatementDetailOut"];
export type StatementLine = components["schemas"]["StatementLineOut"];
export type BookLine = components["schemas"]["BookLineOut"];
export type BankReconciliation = components["schemas"]["BankReconciliationOut"];
export type Imported = components["schemas"]["ImportedOut"];

/** The business's bank accounts (a statement is matched against one account's ledger). */
export function useBankAccounts(businessId: string | undefined) {
  const accounts = useAccounts(businessId);
  return {
    ...accounts,
    data: accounts.data?.filter((a) => a.account_type === "bank" && !a.is_group),
  };
}

export function useStatements(businessId: string | undefined, accountId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["bank", "statements", businessId, accountId],
    enabled: !!businessId && !!accountId,
    queryFn: async () =>
      unwrap(
        await api.GET("/bank/statements", {
          params: { query: { business_id: businessId!, account_id: accountId! } },
        }),
      ),
  });
}

export function useStatement(statementId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["bank", "statement", statementId],
    enabled: !!statementId,
    queryFn: async () =>
      unwrap(
        await api.GET("/bank/statements/{statement_id}", {
          params: { path: { statement_id: statementId! } },
        }),
      ),
  });
}

export function useUnmatchedBookLines(businessId: string | undefined, accountId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["bank", "book-lines", businessId, accountId],
    enabled: !!businessId && !!accountId,
    queryFn: async () =>
      unwrap(
        await api.GET("/bank/accounts/{account_id}/unmatched-book-lines", {
          params: { path: { account_id: accountId! }, query: { business_id: businessId! } },
        }),
      ),
  });
}

export function useReconciliation(businessId: string | undefined, accountId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["bank", "reconciliation", businessId, accountId],
    enabled: !!businessId && !!accountId,
    queryFn: async () =>
      unwrap(
        await api.GET("/bank/accounts/{account_id}/reconciliation", {
          params: { path: { account_id: accountId! }, query: { business_id: businessId! } },
        }),
      ),
  });
}

/** Everything that depends on what is matched: the lists, the sheet and the reconciliation. */
function useRefreshBank() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["bank"] });
}

export function useImportStatement() {
  const api = useApi();
  const refresh = useRefreshBank();
  return useMutation({
    mutationFn: async (v: {
      businessId: string;
      accountId: string;
      file: File;
      opening: string;
      closing: string;
    }) =>
      unwrap(
        await api.POST("/bank/statements", {
          body: { business_id: v.businessId, account_id: v.accountId, file: v.file as unknown as string },
          bodySerializer: () => {
            const form = new FormData();
            form.append("business_id", v.businessId);
            form.append("account_id", v.accountId);
            form.append("file", v.file);
            if (v.opening.trim()) form.append("opening_balance", v.opening.trim());
            if (v.closing.trim()) form.append("closing_balance", v.closing.trim());
            return form;
          },
        }),
      ),
    onSuccess: refresh,
  });
}

export function useAutoMatch(statementId: string) {
  const api = useApi();
  const refresh = useRefreshBank();
  return useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/bank/statements/{statement_id}/auto-match", {
          params: { path: { statement_id: statementId } },
        }),
      ),
    onSuccess: refresh,
  });
}

export function useMatchLine() {
  const api = useApi();
  const refresh = useRefreshBank();
  return useMutation({
    mutationFn: async (v: { lineId: string; bookLineId: string }) =>
      unwrap(
        await api.POST("/bank/lines/{line_id}/match", {
          params: { path: { line_id: v.lineId } },
          body: { book_line_id: v.bookLineId },
        }),
      ),
    onSuccess: refresh,
  });
}

export function useUnmatchLine() {
  const api = useApi();
  const refresh = useRefreshBank();
  return useMutation({
    mutationFn: async (lineId: string) =>
      unwrap(await api.POST("/bank/lines/{line_id}/unmatch", { params: { path: { line_id: lineId } } })),
    onSuccess: refresh,
  });
}

/** An exact decimal without trailing zeros, so "8000.0000" and "8000" compare equal. */
export function normAmount(value: string): string {
  const v = value.trim();
  if (!v.includes(".")) return v;
  return v.replace(/\.?0+$/, "") || "0";
}
