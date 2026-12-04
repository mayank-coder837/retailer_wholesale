import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { unwrap } from "@/routes/catalog/queries";

export type Employee = components["schemas"]["EmployeeOut"];
export type EmployeeDetail = components["schemas"]["EmployeeDetailOut"];
export type EmployeeIn = components["schemas"]["EmployeeIn"];
export type EmployeePatch = components["schemas"]["EmployeePatch"];
export type EmployeeDocument = components["schemas"]["EmployeeDocumentOut"];
export type EmployeeDocumentIn = components["schemas"]["EmployeeDocumentIn"];
export type ExpiringDocument = components["schemas"]["ExpiringDocumentOut"];
export type Gratuity = components["schemas"]["GratuityOut"];
export type PayrollRun = components["schemas"]["PayrollRunOut"];
export type PayrollRunDetail = components["schemas"]["PayrollRunDetailOut"];
export type PayrollLine = components["schemas"]["PayrollLineOut"];
export type PayrollSetting = components["schemas"]["PayrollSettingOut"];

// --- employees ---------------------------------------------------------------------------------------------

export function useEmployees(businessId: string | undefined, status: "active" | "left" | "", q: string) {
  const api = useApi();
  return useQuery({
    queryKey: ["employees", businessId, status, q],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(
        await api.GET("/employees", {
          params: {
            query: { business_id: businessId!, ...(status ? { status } : {}), ...(q ? { q } : {}) },
          },
        }),
      ),
  });
}

export function useExpiringDocuments(businessId: string | undefined, days = 60) {
  const api = useApi();
  return useQuery({
    queryKey: ["employees", "expiring", businessId, days],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(
        await api.GET("/employees/expiring-documents", {
          params: { query: { business_id: businessId!, days } },
        }),
      ),
  });
}

export function useEmployee(employeeId: string) {
  const api = useApi();
  return useQuery({
    queryKey: ["employee", employeeId],
    queryFn: async () =>
      unwrap(await api.GET("/employees/{employee_id}", { params: { path: { employee_id: employeeId } } })),
  });
}

export function useCreateEmployee() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: EmployeeIn) => unwrap(await api.POST("/employees", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["employees"] }),
  });
}

export function useUpdateEmployee(employeeId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: EmployeePatch) =>
      unwrap(
        await api.PATCH("/employees/{employee_id}", { params: { path: { employee_id: employeeId } }, body }),
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(["employee", employeeId], updated);
      void queryClient.invalidateQueries({ queryKey: ["employees"] });
    },
  });
}

export function useAddDocument(employeeId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: EmployeeDocumentIn) =>
      unwrap(
        await api.POST("/employees/{employee_id}/documents", {
          params: { path: { employee_id: employeeId } },
          body,
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["employee", employeeId] });
      void queryClient.invalidateQueries({ queryKey: ["employees", "expiring"] });
    },
  });
}

export function useDeleteDocument(employeeId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (documentId: string) => {
      const result = await api.DELETE("/employee-documents/{document_id}", {
        params: { path: { document_id: documentId } },
      });
      if (result.error !== undefined) throw result.error;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["employee", employeeId] });
      void queryClient.invalidateQueries({ queryKey: ["employees", "expiring"] });
    },
  });
}

export function useGratuity(employeeId: string, asOf: string) {
  const api = useApi();
  return useQuery({
    queryKey: ["employee", employeeId, "gratuity", asOf],
    queryFn: async () =>
      unwrap(
        await api.GET("/employees/{employee_id}/gratuity", {
          params: { path: { employee_id: employeeId }, query: asOf ? { as_of: asOf } : {} },
        }),
      ),
  });
}

// --- payroll -----------------------------------------------------------------------------------------------

export function usePayrollRuns(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["payroll", "runs", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/payroll/runs", { params: { query: { business_id: businessId! } } })),
  });
}

export function usePayrollRun(runId: string) {
  const api = useApi();
  return useQuery({
    queryKey: ["payroll", "run", runId],
    queryFn: async () =>
      unwrap(await api.GET("/payroll/runs/{run_id}", { params: { path: { run_id: runId } } })),
  });
}

export function useCreateRun() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["PayrollRunIn"]) =>
      unwrap(await api.POST("/payroll/runs", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["payroll", "runs"] }),
  });
}

/** Posting, paying and cancelling all change the run and the lists it appears in. */
function useRunAction<TVars>(
  call: (api: ReturnType<typeof useApi>, runId: string, vars: TVars) => Promise<unknown>,
  runId: string,
) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: TVars) => call(api, runId, vars),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["payroll"] });
    },
  });
}

export const usePostRun = (runId: string) =>
  useRunAction<void>(
    async (api, id) =>
      unwrap(await api.POST("/payroll/runs/{run_id}/post", { params: { path: { run_id: id } } })),
    runId,
  );

export const usePayRun = (runId: string) =>
  useRunAction<{ accountId: string }>(
    async (api, id, v) =>
      unwrap(
        await api.POST("/payroll/runs/{run_id}/pay", {
          params: { path: { run_id: id } },
          body: { account_id: v.accountId },
        }),
      ),
    runId,
  );

export const useCancelRun = (runId: string) =>
  useRunAction<{ reason: string; payment: boolean }>(
    async (api, id, v) =>
      unwrap(
        await api.POST(
          v.payment ? "/payroll/runs/{run_id}/cancel-payment" : "/payroll/runs/{run_id}/cancel",
          {
            params: { path: { run_id: id } },
            body: { reason: v.reason },
          },
        ),
      ),
    runId,
  );

export function useDeleteRun(runId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const result = await api.DELETE("/payroll/runs/{run_id}", { params: { path: { run_id: runId } } });
      if (result.error !== undefined) throw result.error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["payroll"] }),
  });
}

export function useUpdateLine(runId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: { lineId: string; body: components["schemas"]["PayrollLinePatch"] }) =>
      unwrap(
        await api.PATCH("/payroll/lines/{line_id}", {
          params: { path: { line_id: v.lineId } },
          body: v.body,
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["payroll", "run", runId] }),
  });
}

export function usePayrollSettings(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["payroll", "settings", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(await api.GET("/payroll/settings", { params: { query: { business_id: businessId! } } })),
  });
}

export function usePutSettings(businessId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["PayrollSettingIn"]) =>
      unwrap(await api.PUT("/payroll/settings", { params: { query: { business_id: businessId } }, body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["payroll", "settings"] }),
  });
}

/** Saves the run's WPS salary file (the API names it and builds it) as a download. */
export async function downloadSif(api: ReturnType<typeof useApi>, runId: string): Promise<void> {
  const result = await api.GET("/payroll/runs/{run_id}/sif", {
    params: { path: { run_id: runId } },
    parseAs: "blob",
  });
  const blob = unwrap(result as { data?: Blob; error?: unknown });
  if (typeof URL.createObjectURL !== "function") return; // no file system to save to (a test)
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `payroll-${runId.slice(0, 8)}.SIF`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
