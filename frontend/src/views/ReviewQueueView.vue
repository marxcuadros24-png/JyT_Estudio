<script setup lang="ts">
import { ArrowLeft, Check, ClipboardCheck, Link2 } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { ApiError } from "../api/client";
import StateBanner from "../components/StateBanner.vue";
import StatusBadge from "../components/StatusBadge.vue";
import {
  useReconcileMutation,
  useResolveReviewMutation,
  useReviewQueueQuery,
} from "../composables/useQueries";
import { useAppStore } from "../stores/app";
import type { ReviewCandidate, ReviewQueueItem } from "../types/api";
import { formatDateTime, formatMoney } from "../utils/format";

const { activeCompany } = useAppStore();
const companyId = computed(() => activeCompany.value?.id ?? null);
const canWrite = computed(
  () => activeCompany.value?.rol_usuario === "ADMIN" || activeCompany.value?.rol_usuario === "CONTADOR"
);

const query = useReviewQueueQuery(companyId);
const reconcileMut = useReconcileMutation(companyId);
const resolveMut = useResolveReviewMutation(companyId);

const items = computed<ReviewQueueItem[]>(() => query.data.value ?? []);
const selectedId = ref<number | null>(null);
const mobileDetailOpen = ref(false);
const actionError = ref<string | null>(null);
const feedbackMsg = ref<string | null>(null);
const amountsByCandidate = ref<Record<number, string>>({});

const selected = computed<ReviewQueueItem | null>(
  () => items.value.find((i) => i.id === selectedId.value) ?? items.value[0] ?? null
);
const acting = computed(() => reconcileMut.isPending.value || resolveMut.isPending.value);
const displayError = computed(() => {
  if (actionError.value) return actionError.value;
  if (query.error.value) {
    return query.error.value instanceof ApiError
      ? query.error.value.message
      : "Error cargando cola de revisión.";
  }
  return null;
});

function seedAmounts(item: ReviewQueueItem | null): void {
  const next: Record<number, string> = {};
  if (!item?.candidatos_json) {
    amountsByCandidate.value = next;
    return;
  }
  for (const cand of item.candidatos_json) {
    next[cand.comprobante_id] = cand.monto_sugerido || cand.saldo_pendiente;
  }
  amountsByCandidate.value = next;
}

watch(
  selected,
  (item) => {
    seedAmounts(item);
    if (!item) mobileDetailOpen.value = false;
  },
  { immediate: true }
);

watch(companyId, () => {
  selectedId.value = null;
  mobileDetailOpen.value = false;
  actionError.value = null;
  feedbackMsg.value = null;
});

function selectItem(item: ReviewQueueItem): void {
  selectedId.value = item.id;
  mobileDetailOpen.value = true;
  actionError.value = null;
  feedbackMsg.value = null;
}

async function reconcileCandidate(cand: ReviewCandidate): Promise<void> {
  if (!selected.value) return;
  const monto = amountsByCandidate.value[cand.comprobante_id] || cand.monto_sugerido;
  actionError.value = null;
  feedbackMsg.value = null;
  try {
    await reconcileMut.mutateAsync({
      itemId: selected.value.id,
      comprobante_id: cand.comprobante_id,
      monto_aplicado: monto,
      version: selected.value.version,
      observacion: `Aprobado manualmente desde Revisión (score ${cand.score})`,
    });
    feedbackMsg.value = `Voucher conciliado con ${cand.referencia} por ${monto}.`;
    mobileDetailOpen.value = false;
  } catch (err) {
    actionError.value = err instanceof ApiError ? err.message : "No se pudo aplicar la conciliación.";
  }
}

async function dismissItem(): Promise<void> {
  if (!selected.value) return;
  actionError.value = null;
  feedbackMsg.value = null;
  try {
    await resolveMut.mutateAsync({ itemId: selected.value.id, version: selected.value.version });
    feedbackMsg.value = `Revisión #${selected.value.id} marcada como resuelta.`;
    mobileDetailOpen.value = false;
  } catch (err) {
    actionError.value = err instanceof ApiError ? err.message : "No se pudo resolver la revisión.";
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 class="text-lg font-semibold">Cola de Revisión Manual</h2>
        <p class="text-xs text-[var(--text-secondary)]">
          Control optimista activo: si otro contador resuelve el caso antes, recibirás aviso inmediato (HTTP 409).
        </p>
      </div>
      <span class="tabular-nums text-xs font-medium text-[var(--text-secondary)]">
        {{ items.length }} pendiente(s)
      </span>
    </div>

    <div
      v-if="feedbackMsg"
      class="rounded-lg border border-emerald-200 bg-[var(--status-success-bg)] px-4 py-3 text-sm text-[var(--status-success)]"
    >
      {{ feedbackMsg }}
    </div>

    <StateBanner v-if="displayError" :message="displayError" @retry="query.refetch()" />

    <div v-if="query.isPending.value" class="grid grid-cols-1 gap-4 lg:grid-cols-12">
      <div class="surface-card h-64 animate-pulse lg:col-span-4" />
      <div class="surface-card h-64 animate-pulse lg:col-span-8" />
    </div>

    <div v-else-if="items.length === 0" class="surface-card flex flex-col items-center p-12 text-center">
      <ClipboardCheck class="mb-2 h-9 w-9 text-[var(--status-success)]" :stroke-width="1.5" />
      <p class="text-sm font-semibold">Cola de revisión al día</p>
      <p class="mt-1 text-xs text-[var(--text-secondary)]">
        No hay vouchers ni empates pendientes de aprobación manual.
      </p>
    </div>

    <div v-else class="grid grid-cols-1 gap-4 lg:grid-cols-12">
      <div
        class="surface-card divide-y divide-[var(--border-subtle)] overflow-hidden lg:col-span-4"
        :class="{ 'hidden lg:block': mobileDetailOpen }"
      >
        <button
          v-for="item in items"
          :key="item.id"
          type="button"
          class="block min-h-[60px] w-full p-3.5 text-left transition-colors"
          :class="selected?.id === item.id ? 'bg-[var(--accent-soft)]' : 'hover:bg-[var(--bg-canvas)]'"
          @click="selectItem(item)"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono-data text-xs font-semibold">
              {{
                item.voucher
                  ? `${item.voucher.entidad} ${item.voucher.numero_operacion || ""}`
                  : `${item.entidad_tipo} #${item.entidad_id}`
              }}
            </span>
            <span v-if="item.voucher" class="tabular-nums text-xs font-semibold">
              {{ formatMoney(item.voucher.monto, item.voucher.moneda) }}
            </span>
          </div>
          <p class="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">{{ item.motivo }}</p>
        </button>
      </div>

      <div
        v-if="selected"
        class="space-y-4 lg:col-span-8"
        :class="{ 'hidden lg:block': !mobileDetailOpen }"
      >
        <button
          type="button"
          class="btn-secondary inline-flex items-center gap-1.5 px-3 text-xs font-medium lg:hidden"
          @click="mobileDetailOpen = false"
        >
          <ArrowLeft class="h-4 w-4" :stroke-width="1.75" />
          Volver a la lista
        </button>

        <div class="surface-card p-4">
          <div class="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] pb-3">
            <div>
              <p class="text-xs font-medium text-[var(--text-secondary)]">
                Revisión #{{ selected.id }} (v{{ selected.version }}) · {{ formatDateTime(selected.creado_en) }}
              </p>
              <p class="mt-1 text-sm font-semibold text-[var(--status-warning)]">
                {{ selected.motivo }}
              </p>
            </div>
            <button
              v-if="canWrite"
              type="button"
              class="btn-secondary inline-flex items-center gap-1.5 px-3 text-xs font-medium"
              :disabled="acting"
              @click="dismissItem"
            >
              <Check class="h-4 w-4" :stroke-width="1.75" />
              Marcar resuelto
            </button>
          </div>

          <div v-if="selected.voucher" class="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div>
              <p class="text-[var(--text-secondary)]">Entidad / Op.</p>
              <p class="font-mono-data mt-0.5 font-semibold">
                {{ selected.voucher.entidad }} {{ selected.voucher.numero_operacion || "—" }}
              </p>
            </div>
            <div>
              <p class="text-[var(--text-secondary)]">Fecha de pago</p>
              <p class="tabular-nums mt-0.5 font-medium">{{ selected.voucher.fecha_pago }}</p>
            </div>
            <div>
              <p class="text-[var(--text-secondary)]">Saldo disponible</p>
              <p class="tabular-nums mt-0.5 font-semibold">
                {{ formatMoney(selected.voucher.saldo_disponible, selected.voucher.moneda) }}
              </p>
            </div>
            <div>
              <p class="text-[var(--text-secondary)]">Contraparte</p>
              <p class="mt-0.5 truncate font-medium">
                {{ selected.voucher.titular_origen_destino || "—" }}
              </p>
            </div>
          </div>
        </div>

        <div class="surface-card overflow-hidden">
          <div class="border-b border-[var(--border-subtle)] px-4 py-3">
            <h3 class="text-sm font-semibold">Comprobantes candidatos</h3>
          </div>

          <div
            v-if="!selected.candidatos_json || selected.candidatos_json.length === 0"
            class="p-6 text-center text-xs text-[var(--text-secondary)]"
          >
            No se encontraron comprobantes sugeridos automáticamente para este caso.
          </div>

          <div v-else class="divide-y divide-[var(--border-subtle)]">
            <div
              v-for="cand in selected.candidatos_json"
              :key="cand.comprobante_id"
              class="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="font-mono-data text-sm font-semibold">{{ cand.referencia }}</span>
                  <StatusBadge :status="`Score ${cand.score}`" />
                  <span class="tabular-nums text-xs text-[var(--text-secondary)]">
                    Saldo: {{ cand.saldo_pendiente }}
                  </span>
                </div>
                <p v-if="cand.razon_social" class="mt-1 truncate text-xs text-[var(--text-secondary)]">
                  {{ cand.razon_social }} · {{ cand.ruc_contraparte }}
                </p>
                <p v-if="cand.razones?.length" class="mt-1 text-xs text-[var(--text-secondary)]">
                  {{ cand.razones.join(" · ") }}
                </p>
              </div>

              <div v-if="canWrite" class="flex items-center gap-2 shrink-0">
                <input
                  v-model="amountsByCandidate[cand.comprobante_id]"
                  type="text"
                  inputmode="decimal"
                  aria-label="Monto a aplicar"
                  class="font-mono-data w-28 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-2 text-right text-sm"
                />
                <button
                  type="button"
                  class="btn-primary inline-flex items-center gap-1.5 px-3 text-xs font-medium"
                  :disabled="acting"
                  @click="reconcileCandidate(cand)"
                >
                  <Link2 class="h-4 w-4" :stroke-width="1.75" />
                  Conciliar
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
