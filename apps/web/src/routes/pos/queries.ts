import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { unwrap } from "@/routes/catalog/queries";

export type Register = components["schemas"]["RegisterOut"];
export type RegisterIn = components["schemas"]["RegisterIn"];
export type ShiftSummary = components["schemas"]["ShiftSummaryOut"];
export type PosSaleIn = components["schemas"]["PosSaleIn"];
export type PosSale = components["schemas"]["PosSaleOut"];
export type Product = components["schemas"]["ProductOut"];
export type SaleLookup = components["schemas"]["SaleLookupOut"];
export type PosReturn = components["schemas"]["PosReturnOut"];
export type Quote = components["schemas"]["QuoteOut"];

export function useRegisters(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["pos", "registers", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/pos/registers", { params: { query: { business_id: businessId! } } })),
  });
}

/** The register's open shift with its running figures (the X report), or null when none is open. */
export function useCurrentShift(registerId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["pos", "shift", registerId],
    enabled: !!registerId,
    queryFn: async () => {
      const result = await api.GET("/pos/registers/{register_id}/shift", {
        params: { path: { register_id: registerId! } },
      });
      if (result.error !== undefined) throw result.error;
      return (result.data ?? null) as ShiftSummary | null;
    },
  });
}

export function useCreateRegister() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: RegisterIn) => unwrap(await api.POST("/pos/registers", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["pos", "registers"] }),
  });
}

export function useOpenShift() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: { registerId: string; openingFloat: string }) =>
      unwrap(
        await api.POST("/pos/shifts", {
          body: { register_id: v.registerId, opening_float: v.openingFloat.trim() || "0" },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["pos", "shift"] }),
  });
}

export function useCloseShift(shiftId: string | undefined) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (countedCash: string) =>
      unwrap(
        await api.POST("/pos/shifts/{shift_id}/close", {
          params: { path: { shift_id: shiftId! } },
          body: { counted_cash: countedCash.trim() || "0" },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["pos", "shift"] }),
  });
}

/**
 * Rings up a sale. The Idempotency-Key makes a retry (a lost connection, a double press) ring it once: the same
 * key is kept until the sale succeeds, and a new sale gets a new key.
 */
export function useSell() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: { body: PosSaleIn; key: string }) =>
      unwrap(await api.POST("/pos/sales", { body: v.body, headers: { "Idempotency-Key": v.key } })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["pos", "shift"] });
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
    },
  });
}

/** A till sale by its invoice number, with the lines that can still come back. */
export function useFindSale() {
  const api = useApi();
  return useMutation({
    mutationFn: async (v: { businessId: string; number: string }) =>
      unwrap(
        await api.GET("/pos/sales/lookup", {
          params: { query: { business_id: v.businessId, number: v.number.trim() } },
        }),
      ),
  });
}

/** Takes goods of a till sale back and refunds the customer from the open shift's till. */
export function useGiveBack() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["PosReturnIn"]) =>
      unwrap(await api.POST("/pos/returns", { body })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["pos", "shift"] });
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
    },
  });
}
