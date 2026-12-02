import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { unwrap } from "@/routes/catalog/queries";

export type ApprovalRequest = components["schemas"]["RequestOut"];
export type ApprovalRule = components["schemas"]["RuleOut"];
export type RuleIn = components["schemas"]["RuleIn"];

/** The kinds of document a rule can ask approval for (the API accepts any document type code). */
export const RULE_DOC_TYPES = [
  "quotation",
  "sales_order",
  "sales_invoice",
  "sales_return",
  "purchase_order",
  "purchase_bill",
  "purchase_return",
  "stock_adjustment",
  "payment",
  "expense",
] as const;

export function useApprovalRequests(businessId: string | undefined, status: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["approvals", "requests", businessId, status],
    enabled: !!businessId,
    queryFn: async () => {
      const query: { business_id: string; request_status?: string } = { business_id: businessId! };
      if (status) query.request_status = status;
      return unwrap(await api.GET("/approvals/requests", { params: { query } }));
    },
  });
}

export function useApprovalRules(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["approvals", "rules", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/approvals/rules", { params: { query: { business_id: businessId! } } })),
  });
}

/** Approve or reject a waiting request, with an optional reason; refreshes the inbox. */
export function useDecide() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: { id: string; approve: boolean; reason: string }) => {
      const body = { reason: v.reason.trim() || null };
      const params = { path: { request_id: v.id } };
      return unwrap(
        v.approve
          ? await api.POST("/approvals/requests/{request_id}/approve", { params, body })
          : await api.POST("/approvals/requests/{request_id}/reject", { params, body }),
      );
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["approvals"] }),
  });
}

export function usePutRule() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: RuleIn) => unwrap(await api.PUT("/approvals/rules", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["approvals", "rules"] }),
  });
}

export function useDeleteRule() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (ruleId: string) => {
      const result = await api.DELETE("/approvals/rules/{rule_id}", {
        params: { path: { rule_id: ruleId } },
      });
      if (result.error !== undefined) throw result.error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["approvals", "rules"] }),
  });
}

/** Where a document of this kind opens, when it has a screen of its own. */
export function documentPath(docType: string, documentId: string): string | null {
  if (["quotation", "sales_order", "delivery_note", "sales_invoice", "sales_return"].includes(docType)) {
    return `/sales/${documentId}`;
  }
  if (["purchase_order", "goods_receipt", "purchase_bill", "purchase_return"].includes(docType)) {
    return `/purchases/${documentId}`;
  }
  return null;
}
