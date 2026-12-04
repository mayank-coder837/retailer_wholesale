import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { unwrap } from "@/routes/catalog/queries";

export type ReminderPolicy = components["schemas"]["PolicyOut"];
export type PolicyIn = components["schemas"]["PolicyIn"];
export type Reminder = components["schemas"]["ReminderOut"];
export type RunResult = components["schemas"]["RunOut"];

export function useReminderPolicy(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["reminders", "policy", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/reminders/policy", { params: { query: { business_id: businessId! } } })),
  });
}

export function useReminders(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["reminders", "list", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/reminders", { params: { query: { business_id: businessId! } } })),
  });
}

export function usePutPolicy() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: PolicyIn) => unwrap(await api.PUT("/reminders/policy", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reminders", "policy"] }),
  });
}

/** The automatic run: each customer reaching a new overdue stage is reminded once; safe to repeat. */
export function useRunReminders() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (businessId: string) =>
      unwrap(await api.POST("/reminders/run", { body: { business_id: businessId } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reminders", "list"] }),
  });
}

export function useSendNow() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: { businessId: string; partyId: string }) =>
      unwrap(
        await api.POST("/reminders/parties/{party_id}/send", {
          params: { path: { party_id: v.partyId } },
          body: { business_id: v.businessId },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reminders", "list"] }),
  });
}

/** Sends one customer a statement of account now: every open invoice and what they owe. */
export function useSendStatement() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: { businessId: string; partyId: string }) =>
      unwrap(
        await api.POST("/reminders/parties/{party_id}/statement", {
          params: { path: { party_id: v.partyId } },
          body: { business_id: v.businessId },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reminders", "list"] }),
  });
}

/** "1, 7, 14" → [1, 7, 14]; null when it is not up to eight different whole days from 1 to 365. */
export function parseStages(text: string): number[] | null {
  const parts = text
    .split(/[,\s]+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0 || parts.length > 8) return null;
  const days = parts.map((p) => (/^\d+$/.test(p) ? Number(p) : NaN));
  if (days.some((d) => !(d >= 1 && d <= 365))) return null;
  if (new Set(days).size !== days.length) return null; // each day once
  return days;
}
