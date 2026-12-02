import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { unwrap } from "@/routes/catalog/queries";

export type StockCount = components["schemas"]["CountOut"];
export type CountLine = components["schemas"]["CountLineOut"];
export type CountIn = components["schemas"]["CountIn"];
export type Uncounted = components["schemas"]["FinishIn"]["uncounted"];

export function useStockCounts(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["stock-counts", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/stock-counts", { params: { query: { business_id: businessId! } } })),
  });
}

export function useStockCount(countId: string) {
  const api = useApi();
  return useQuery({
    queryKey: ["stock-count", countId],
    queryFn: async () =>
      unwrap(await api.GET("/stock-counts/{count_id}", { params: { path: { count_id: countId } } })),
  });
}

export function useStartCount() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: CountIn) => unwrap(await api.POST("/stock-counts", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["stock-counts"] }),
  });
}

/** Save the quantities counted so far; a line left empty stays uncounted. */
export function useRecordCounts(countId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (lines: { line_id: string; counted_qty: string }[]) =>
      unwrap(
        await api.PUT("/stock-counts/{count_id}/counted", {
          params: { path: { count_id: countId } },
          body: { lines, found: [] },
        }),
      ),
    onSuccess: (count) => queryClient.setQueryData(["stock-count", countId], count),
  });
}

export function useFinishCount(countId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (uncounted: Uncounted) =>
      unwrap(
        await api.POST("/stock-counts/{count_id}/finish", {
          params: { path: { count_id: countId } },
          body: { uncounted },
        }),
      ),
    onSuccess: (count) => {
      queryClient.setQueryData(["stock-count", countId], count);
      void queryClient.invalidateQueries({ queryKey: ["stock-counts"] });
    },
  });
}

export function useCancelCount(countId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/stock-counts/{count_id}/cancel", { params: { path: { count_id: countId } } })),
    onSuccess: (count) => {
      queryClient.setQueryData(["stock-count", countId], count);
      void queryClient.invalidateQueries({ queryKey: ["stock-counts"] });
    },
  });
}
