import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { computed, type Ref } from "vue";
import { api } from "../api/client";

export function useReviewQueueQuery(companyId: Ref<number | null>) {
  return useQuery({
    queryKey: computed(() => ["review-queue", companyId.value]),
    enabled: computed(() => companyId.value !== null),
    queryFn: ({ signal }) => api.listReviewQueue(companyId.value!, false, signal),
  });
}

export function useReconcileMutation(companyId: Ref<number | null>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: {
      itemId: number;
      comprobante_id: number;
      monto_aplicado: string;
      version: number;
      observacion?: string;
    }) =>
      api.reconcileReviewItem(companyId.value!, vars.itemId, {
        comprobante_id: vars.comprobante_id,
        monto_aplicado: vars.monto_aplicado,
        version: vars.version,
        observacion: vars.observacion,
      }),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["review-queue", companyId.value] });
      void qc.invalidateQueries({ queryKey: ["allocations", companyId.value] });
      void qc.invalidateQueries({ queryKey: ["dashboard", companyId.value] });
    },
  });
}

export function useResolveReviewMutation(companyId: Ref<number | null>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { itemId: number; version: number }) =>
      api.resolveReviewItem(companyId.value!, vars.itemId, vars.version),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["review-queue", companyId.value] });
      void qc.invalidateQueries({ queryKey: ["dashboard", companyId.value] });
    },
  });
}

export function useAllocationsQuery(companyId: Ref<number | null>, onlyActive: Ref<boolean>) {
  return useQuery({
    queryKey: computed(() => ["allocations", companyId.value, onlyActive.value]),
    enabled: computed(() => companyId.value !== null),
    queryFn: ({ signal }) => api.listAllocations(companyId.value!, onlyActive.value, signal),
  });
}

export function useCancelAllocationMutation(companyId: Ref<number | null>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { allocationId: number; motivo: string }) =>
      api.cancelAllocation(companyId.value!, vars.allocationId, vars.motivo),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["allocations", companyId.value] });
      void qc.invalidateQueries({ queryKey: ["dashboard", companyId.value] });
      void qc.invalidateQueries({ queryKey: ["review-queue", companyId.value] });
    },
  });
}

export function useRoutePrefetch() {
  const qc = useQueryClient();

  function prefetchForPath(path: string, companyId: number | null): void {
    if (companyId === null) return;
    if (path === "/app/revision") {
      void qc.prefetchQuery({
        queryKey: ["review-queue", companyId],
        queryFn: ({ signal }) => api.listReviewQueue(companyId, false, signal),
      });
    } else if (path === "/app/conciliaciones") {
      void qc.prefetchQuery({
        queryKey: ["allocations", companyId, true],
        queryFn: ({ signal }) => api.listAllocations(companyId, true, signal),
      });
    }
  }

  return { prefetchForPath };
}
