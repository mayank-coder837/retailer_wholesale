import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { inputClass } from "@/components/field";
import { cn } from "@/lib/utils";
import { unwrap } from "@/routes/catalog/queries";
import { useBusiness } from "@/shell/use-business";
import { problemText } from "@/lib/problem";

/**
 * The cost centre a draft document carries: pick one (or none) and everything the document posts is labelled with
 * it, so profit can be read by centre. Shown on a draft's page; nothing is shown when the business has no centres.
 */
export function CostCentreTag({ docId }: { docId: string }) {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const queryClient = useQueryClient();
  const { current } = useBusiness();
  const centres = useQuery({
    queryKey: ["cost-centres", current?.id, "active"],
    enabled: !!current,
    queryFn: async () =>
      unwrap(await api.GET("/cost-centres", { params: { query: { business_id: current!.id } } })),
  });
  const tag = useQuery({
    queryKey: ["document-cost-centre", docId],
    queryFn: async () =>
      unwrap(
        await api.GET("/documents/{document_id}/cost-centre", { params: { path: { document_id: docId } } }),
      ),
  });
  const set = useMutation({
    mutationFn: async (costCentreId: string | null) => {
      const result = await api.PUT("/documents/{document_id}/cost-centre", {
        params: { path: { document_id: docId } },
        body: { cost_centre_id: costCentreId },
      });
      if (result.error !== undefined) throw result.error;
      return costCentreId;
    },
    onSuccess: (id) => queryClient.setQueryData(["document-cost-centre", docId], { cost_centre_id: id }),
  });

  if (!centres.data || centres.data.length === 0) return null;
  return (
    <label className="flex max-w-xs flex-col gap-1 text-sm font-medium">
      {t("costCentres.tag")}
      <select
        className={cn(inputClass)}
        value={tag.data?.cost_centre_id ?? ""}
        disabled={set.isPending || !tag.data}
        onChange={(e) => set.mutate(e.target.value || null)}
      >
        <option value="">{t("costCentres.noTag")}</option>
        {centres.data.map((c) => (
          <option key={c.id} value={c.id}>
            {c.code} · {i18n.language === "ar" ? c.name_ar : c.name_en}
          </option>
        ))}
      </select>
      {set.isError && (
        <span role="alert" className="text-xs text-destructive">
          {problemText(t, "costCentres.errors", set.error, "costCentres.errors.generic")}
        </span>
      )}
    </label>
  );
}
