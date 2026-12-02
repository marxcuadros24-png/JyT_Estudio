<script setup lang="ts">
import { CheckCircle2, Undo2 } from "lucide-vue-next";
import { computed, ref } from "vue";
import { ApiError } from "../api/client";
import StateBanner from "../components/StateBanner.vue";
import StatusBadge from "../components/StatusBadge.vue";
import { useAllocationsQuery, useCancelAllocationMutation } from "../composables/useQueries";
import { useAppStore } from "../stores/app";
import type { PaymentAllocation } from "../types/api";
import { formatDateTime, formatMoney } from "../utils/format";

const { activeCompany } = useAppStore();
const companyId = computed(() => activeCompany.value?.id ?? null);
const canWrite = computed(
  () => activeCompany.value?.rol_usuario === "ADMIN" || activeCompany.value?.rol_usuario === "CONTADOR"
);

const onlyActive = ref(true);
const query = useAllocationsQuery(companyId, onlyActive);
const cancelMut = useCancelAllocationMutation(companyId);

const items = computed<PaymentAllocation[]>(() => query.data.value ?? []);
const cancelingTarget = ref<PaymentAllocation | null>(null);
const cancelReason = ref("");
const actionError = ref<string | null>(null);

const displayError = computed(() => {
  if (actionError.value) return actionError.value;
  if (query.error.value) {
    return query.error.value instanceof ApiError
      ? query.error.value.message
      : "Error cargando conciliaciones.";
  }
  return null;
});

function openCancel(alloc: PaymentAllocation): void {
  cancelingTarget.value = alloc;
  cancelReason.value = "";
  actionError.value = null;
}

async function confirmCancel(): Promise<void> {
  if (!cancelingTarget.value) return;
  actionError.value = null;
  try {
    await cancelMut.mutateAsync({
      allocationId: cancelingTarget.value.id,
      motivo: cancelReason.value.trim() || "Anulado desde panel web",
    });
    cancelingTarget.value = null;
  } catch (err) {
    actionError.value = err instanceof ApiError ? err.message : "No se pudo anular la conciliación.";
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 class="text-lg font-semibold">Conciliaciones aplicadas</h2>
        <p class="text-xs text-[var(--text-secondary)]">
          Historial auditable de cruces con anulación lógica (soft-cancel) y recálculo automático de saldos.
        </p>
      </div>
      <label class="inline-flex min-h-[44px] cursor-pointer items-center gap-2 text-sm">
        <input v-model="onlyActive" type="checkbox" class="h-4 w-4 accent-[var(--accent-primary)]" />
        Solo activas
      </label>
    </div>

    <StateBanner v-if="displayError" :message="displayError" @retry="query.refetch()" />

    <div v-if="query.isPending.value" class="surface-card space-y-3 p-4">
      <div v-for="n in 5" :key="n" class="h-10 animate-pulse rounded bg-slate-100" />
    </div>

    <div v-else-if="items.length === 0" class="surface-card flex flex-col items-center p-10 text-center">
      <CheckCircle2 class="mb-2 h-8 w-8 text-[var(--text-secondary)]" :stroke-width="1.5" />
      <p class="text-sm font-medium">Sin conciliaciones registradas</p>
    </div>

    <template v-else>
      <!-- Tarjetas priorizadas en móvil -->
      <div class="space-y-2 md:hidden">
        <div v-for="a in items" :key="`m-${a.id}`" class="surface-card space-y-2 p-4">
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <p class="font-mono-data text-xs font-semibold">{{ a.comprobante_referencia }}</p>
              <p class="truncate text-xs text-[var(--text-secondary)]">
                {{ a.comprobante_contraparte || "—" }}
              </p>
            </div>
            <StatusBadge :status="a.activa ? 'ACTIVA' : 'ANULADA'" />
          </div>

          <div class="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span class="font-mono-data">
              {{ a.voucher_entidad }} {{ a.voucher_operacion || "—" }} · {{ a.voucher_fecha }}
            </span>
            <span class="tabular-nums text-sm font-semibold text-[var(--text-primary)]">
              {{ formatMoney(a.monto_aplicado, a.moneda_comprobante) }}
            </span>
          </div>

          <div class="flex items-center justify-between border-t border-[var(--border-subtle)] pt-2">
            <span class="text-[11px] text-[var(--text-secondary)]">
              {{ a.metodo }} {{ a.score ? `(${a.score})` : "" }}
            </span>
            <button
              v-if="a.activa && canWrite"
              type="button"
              class="btn-secondary inline-flex items-center gap-1.5 px-3 text-xs font-medium text-[var(--status-danger)]"
              @click="openCancel(a)"
            >
              <Undo2 class="h-3.5 w-3.5" :stroke-width="1.75" />
              Anular
            </button>
            <span v-else class="text-xs text-[var(--text-secondary)]">
              {{ a.anulada_por_username || "Anulada" }}
            </span>
          </div>
        </div>
      </div>

      <!-- Tabla en escritorio -->
      <div class="surface-card hidden overflow-x-auto md:block">
        <table class="w-full border-collapse text-left text-sm">
          <thead>
            <tr class="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs text-[var(--text-secondary)]">
              <th class="px-4 py-2.5 font-medium">Comprobante</th>
              <th class="px-4 py-2.5 font-medium">Voucher</th>
              <th class="px-4 py-2.5 text-right font-medium">Monto aplicado</th>
              <th class="px-4 py-2.5 font-medium">Método / Score</th>
              <th class="px-4 py-2.5 font-medium">Estado</th>
              <th class="px-4 py-2.5 text-right font-medium">Acción</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[var(--border-subtle)]">
            <tr v-for="a in items" :key="a.id">
              <td class="px-4 py-2.5">
                <p class="font-mono-data text-xs font-semibold">{{ a.comprobante_referencia }}</p>
                <p class="max-w-[200px] truncate text-xs text-[var(--text-secondary)]">
                  {{ a.comprobante_contraparte || "—" }}
                </p>
              </td>
              <td class="px-4 py-2.5">
                <p class="font-mono-data text-xs font-medium">
                  {{ a.voucher_entidad }} {{ a.voucher_operacion || "—" }}
                </p>
                <p class="tabular-nums text-[11px] text-[var(--text-secondary)]">{{ a.voucher_fecha }}</p>
              </td>
              <td class="tabular-nums px-4 py-2.5 text-right font-semibold">
                {{ formatMoney(a.monto_aplicado, a.moneda_comprobante) }}
              </td>
              <td class="px-4 py-2.5 text-xs">
                <p>{{ a.metodo }} {{ a.score ? `(${a.score})` : "" }}</p>
                <p class="text-[11px] text-[var(--text-secondary)]">
                  {{ a.creado_por_username ? `por ${a.creado_por_username}` : formatDateTime(a.creado_en) }}
                </p>
              </td>
              <td class="px-4 py-2.5">
                <StatusBadge :status="a.activa ? 'ACTIVA' : 'ANULADA'" />
              </td>
              <td class="px-4 py-2.5 text-right">
                <button
                  v-if="a.activa && canWrite"
                  type="button"
                  class="btn-secondary inline-flex items-center gap-1.5 px-2.5 text-xs font-medium text-[var(--status-danger)]"
                  @click="openCancel(a)"
                >
                  <Undo2 class="h-3.5 w-3.5" :stroke-width="1.75" />
                  Anular
                </button>
                <span v-else class="text-xs text-[var(--text-secondary)]">
                  {{ a.anulada_por_username || "Anulada" }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <div
      v-if="cancelingTarget"
      class="fixed inset-0 z-40 flex items-end justify-center bg-slate-900/40 p-0 sm:items-center sm:p-4"
      @click.self="cancelingTarget = null"
    >
      <div
        class="surface-card w-full max-w-md rounded-b-none p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] sm:rounded-lg sm:pb-5"
      >
        <h3 class="text-base font-semibold">Anular conciliación #{{ cancelingTarget.id }}</h3>
        <p class="mt-1 text-xs text-[var(--text-secondary)]">
          El comprobante {{ cancelingTarget.comprobante_referencia }} y el voucher volverán a recalcular su saldo disponible.
        </p>
        <div class="mt-4">
          <label for="cancel-reason" class="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
            Motivo de anulación
          </label>
          <input
            id="cancel-reason"
            v-model="cancelReason"
            type="text"
            placeholder="Ej. Reclasificación a otra factura"
            class="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
          />
        </div>
        <div class="mt-5 flex justify-end gap-2">
          <button
            type="button"
            class="btn-secondary px-4 text-sm font-medium"
            @click="cancelingTarget = null"
          >
            Cancelar
          </button>
          <button
            type="button"
            class="inline-flex min-h-[44px] items-center rounded-md bg-[var(--status-danger)] px-4 text-sm font-medium text-white disabled:opacity-50"
            :disabled="cancelMut.isPending.value"
            @click="confirmCancel"
          >
            {{ cancelMut.isPending.value ? "Anulando..." : "Confirmar anulación" }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
