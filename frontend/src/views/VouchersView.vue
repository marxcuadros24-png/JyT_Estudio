<script setup lang="ts">
import { Building2, ChevronLeft, ChevronRight, Info, Receipt, RefreshCw, Upload } from "lucide-vue-next";
import { computed, onUnmounted, ref, watch } from "vue";
import { api, ApiError, isAbortError } from "../api/client";
import StateBanner from "../components/StateBanner.vue";
import StatusBadge from "../components/StatusBadge.vue";
import TableSkeleton from "../components/skeletons/TableSkeleton.vue";
import { useAppStore } from "../stores/app";
import type { Voucher, VoucherFileStatus } from "../types/api";
import { formatMoney } from "../utils/format";

const { activeCompany } = useAppStore();

const items = ref<Voucher[]>([]);
const totalCount = ref(0);
const page = ref(1);
const pageSize = 50;
const loading = ref(false);
const uploading = ref(false);
const processingFile = ref<VoucherFileStatus | null>(null);
const errorMsg = ref<string | null>(null);
const uploadMsg = ref<string | null>(null);

const direccion = ref("");
const estado = ref("");
const entidad = ref("");

let controller: AbortController | null = null;
let pollTimer: number | null = null;

const totalPages = computed(() => Math.max(1, Math.ceil(totalCount.value / pageSize)));
const canWrite = computed(
  () => activeCompany.value?.rol_usuario === "ADMIN" || activeCompany.value?.rol_usuario === "CONTADOR"
);

function stopPolling(): void {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer);
    pollTimer = null;
  }
}

async function load(): Promise<void> {
  controller?.abort();
  if (!activeCompany.value) {
    items.value = [];
    totalCount.value = 0;
    return;
  }
  controller = new AbortController();
  loading.value = true;
  errorMsg.value = null;
  try {
    const res = await api.listVouchers(
      activeCompany.value.id,
      {
        direccion: direccion.value || undefined,
        estado_conciliacion: estado.value || undefined,
        entidad: entidad.value || undefined,
        page: page.value,
        page_size: pageSize,
      },
      controller.signal
    );
    items.value = res.results;
    totalCount.value = res.count;
  } catch (err) {
    if (isAbortError(err)) return;
    errorMsg.value = err instanceof ApiError ? err.message : "Error cargando vouchers.";
  } finally {
    loading.value = false;
  }
}

async function onFileSelected(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file || !activeCompany.value) return;

  const companyId = activeCompany.value.id;
  uploading.value = true;
  errorMsg.value = null;
  uploadMsg.value = null;
  try {
    const fileStatus = await api.uploadVoucher(companyId, file);
    processingFile.value = fileStatus;
    startFilePolling(companyId, fileStatus.id);
  } catch (err) {
    errorMsg.value = err instanceof ApiError ? err.message : "Error al subir el archivo.";
  } finally {
    uploading.value = false;
    input.value = "";
  }
}

function startFilePolling(companyId: number, fileId: number): void {
  stopPolling();
  pollTimer = window.setInterval(async () => {
    try {
      const status = await api.getVoucherFileStatus(companyId, fileId);
      processingFile.value = status;
      if (status.estado !== "PENDIENTE") {
        stopPolling();
        processingFile.value = null;
        if (status.estado === "PROCESADO") {
          uploadMsg.value = `Archivo '${status.nombre}' procesado: ${status.vouchers_count} voucher(s) registrado(s).`;
          await load();
        } else {
          errorMsg.value = `Archivo '${status.nombre}' rechazado: ${status.detalle_error || "revisar contenido"}`;
        }
      }
    } catch {
      stopPolling();
      processingFile.value = null;
    }
  }, 2000);
}

watch(
  [() => activeCompany.value?.id, direccion, estado, entidad],
  () => {
    stopPolling();
    processingFile.value = null;
    uploadMsg.value = null;
    items.value = [];
    if (page.value !== 1) {
      page.value = 1;
      return;
    }
    void load();
  },
  { immediate: true }
);

watch(page, () => void load());
onUnmounted(() => {
  controller?.abort();
  stopPolling();
});
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-lg font-semibold">Vouchers de pago</h2>
        <p class="tabular-nums text-xs text-[var(--text-secondary)]">
          {{ totalCount }} voucher(s) · Validación real por cabecera binaria, SHA-256 y reglas por banco.
        </p>
      </div>

      <label
        v-if="canWrite"
        class="btn-primary inline-flex cursor-pointer items-center gap-2 px-4 text-sm font-medium"
        :class="{ 'pointer-events-none opacity-60': uploading || processingFile !== null || !activeCompany }"
      >
        <Upload class="h-4 w-4" :stroke-width="1.75" />
        <span>{{ uploading ? "Subiendo..." : "Subir voucher (JPG/PNG/PDF)" }}</span>
        <input
          type="file"
          accept=".jpg,.jpeg,.png,.webp,.pdf"
          class="sr-only"
          :disabled="uploading || processingFile !== null || !activeCompany"
          @change="onFileSelected"
        />
      </label>
    </div>

    <!-- Confirmación explícita de empresa destino + aviso de envío a IA externa -->
    <div
      v-if="activeCompany && canWrite"
      class="flex flex-col gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--accent-soft)] px-4 py-3 text-xs sm:flex-row sm:items-center sm:justify-between"
    >
      <div class="flex items-center gap-2 font-medium text-[var(--accent-primary)]">
        <Building2 class="h-4 w-4 shrink-0" :stroke-width="1.75" />
        <span>
          Destino de carga: <strong>{{ activeCompany.razon_social }}</strong> (RUC {{ activeCompany.ruc }})
        </span>
      </div>
      <div class="flex items-center gap-1.5 text-[var(--text-secondary)]">
        <Info class="h-3.5 w-3.5 shrink-0" :stroke-width="1.75" />
        <span>El archivo se procesará mediante IA externa (Google Gemini) para extraer los datos.</span>
      </div>
    </div>

    <div
      v-if="processingFile"
      class="flex items-center gap-3 rounded-lg border border-amber-200 bg-[var(--status-warning-bg)] px-4 py-3 text-sm text-[var(--status-warning)]"
    >
      <RefreshCw class="h-4 w-4 animate-spin shrink-0" :stroke-width="1.75" />
      <span>Procesando <strong>{{ processingFile.nombre }}</strong> con IA en segundo plano...</span>
    </div>

    <div
      v-if="uploadMsg"
      class="rounded-lg border border-emerald-200 bg-[var(--status-success-bg)] px-4 py-3 text-sm text-[var(--status-success)]"
    >
      {{ uploadMsg }}
    </div>

    <StateBanner v-if="errorMsg" :message="errorMsg" @retry="load" />

    <div class="surface-card flex flex-wrap gap-2 p-3">
      <select
        v-model="direccion"
        aria-label="Dirección"
        class="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
      >
        <option value="">Egreso + Ingreso</option>
        <option value="INGRESO">Ingreso (Cobro)</option>
        <option value="EGRESO">Egreso (Pago)</option>
      </select>

      <select
        v-model="estado"
        aria-label="Estado de conciliación"
        class="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
      >
        <option value="">Todos los estados</option>
        <option value="PENDIENTE">Pendiente</option>
        <option value="PARCIAL">Parcial</option>
        <option value="CONCILIADO">Conciliado</option>
        <option value="REVISION_MANUAL">Revisión Manual</option>
      </select>

      <select
        v-model="entidad"
        aria-label="Entidad bancaria"
        class="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
      >
        <option value="">Todas las entidades</option>
        <option v-for="b in ['BCP', 'BBVA', 'INTERBANK', 'SCOTIABANK', 'YAPE', 'PLIN', 'BN', 'OTRO']" :key="b" :value="b">
          {{ b }}
        </option>
      </select>
    </div>

    <TableSkeleton v-if="loading" :rows="5" :columns="5" />

    <div v-else-if="items.length === 0" class="surface-card flex flex-col items-center p-10 text-center">
      <Receipt class="mb-2 h-8 w-8 text-[var(--text-secondary)]" :stroke-width="1.5" />
      <p class="text-sm font-medium">Sin vouchers registrados</p>
      <p class="mt-1 text-xs text-[var(--text-secondary)]">
        Sube una constancia de BCP, BBVA, Interbank, Scotiabank, Yape o Plin (máximo 10 páginas por PDF).
      </p>
    </div>

    <template v-else>
      <div class="surface-card hidden overflow-x-auto md:block">
        <table class="w-full border-collapse text-left text-sm">
          <thead>
            <tr class="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs text-[var(--text-secondary)]">
              <th class="px-4 py-2.5 font-medium">Entidad / Operación</th>
              <th class="px-4 py-2.5 font-medium">Dirección</th>
              <th class="px-4 py-2.5 font-medium">Fecha</th>
              <th class="px-4 py-2.5 font-medium">Contraparte</th>
              <th class="px-4 py-2.5 text-right font-medium">Monto</th>
              <th class="px-4 py-2.5 text-right font-medium">Disponible</th>
              <th class="px-4 py-2.5 font-medium">Estado</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[var(--border-subtle)]">
            <tr v-for="v in items" :key="v.id">
              <td class="px-4 py-2.5">
                <p class="text-xs font-semibold">{{ v.entidad }}</p>
                <p class="font-mono-data text-xs text-[var(--text-secondary)]">
                  {{ v.numero_operacion || "SIN NRO." }}
                </p>
              </td>
              <td class="px-4 py-2.5">
                <StatusBadge v-if="v.direccion" :status="v.direccion" />
                <span v-else class="text-xs text-[var(--text-secondary)]">—</span>
              </td>
              <td class="tabular-nums px-4 py-2.5 text-xs">{{ v.fecha_pago }}</td>
              <td class="max-w-[220px] truncate px-4 py-2.5 text-xs">
                {{ v.titular_origen_destino || "—" }}
              </td>
              <td class="tabular-nums px-4 py-2.5 text-right font-medium">
                {{ formatMoney(v.monto, v.moneda) }}
              </td>
              <td class="tabular-nums px-4 py-2.5 text-right font-semibold">
                {{ formatMoney(v.saldo_disponible, v.moneda) }}
              </td>
              <td class="px-4 py-2.5"><StatusBadge :status="v.estado_conciliacion" /></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="space-y-2.5 md:hidden">
        <div v-for="v in items" :key="v.id" class="surface-card p-4">
          <div class="flex items-start justify-between gap-2">
            <div>
              <p class="text-sm font-semibold">{{ v.entidad }}</p>
              <p class="font-mono-data text-xs text-[var(--text-secondary)]">
                {{ v.numero_operacion || "SIN NRO." }}
              </p>
            </div>
            <StatusBadge :status="v.estado_conciliacion" />
          </div>
          <p class="mt-2 truncate text-xs text-[var(--text-secondary)]">
            {{ v.titular_origen_destino || "—" }}
          </p>
          <div class="mt-3 flex items-baseline justify-between border-t border-[var(--border-subtle)] pt-2">
            <span class="tabular-nums text-xs text-[var(--text-secondary)]">{{ v.fecha_pago }}</span>
            <span class="tabular-nums text-sm font-semibold">{{ formatMoney(v.monto, v.moneda) }}</span>
          </div>
        </div>
      </div>

      <div v-if="totalPages > 1" class="flex items-center justify-between pt-2">
        <button
          type="button"
          class="btn-secondary inline-flex items-center gap-1 px-3 text-xs font-medium"
          :disabled="page <= 1"
          @click="page -= 1"
        >
          <ChevronLeft class="h-4 w-4" :stroke-width="1.75" />
          Anterior
        </button>
        <span class="tabular-nums text-xs text-[var(--text-secondary)]">
          Página {{ page }} de {{ totalPages }}
        </span>
        <button
          type="button"
          class="btn-secondary inline-flex items-center gap-1 px-3 text-xs font-medium"
          :disabled="page >= totalPages"
          @click="page += 1"
        >
          Siguiente
          <ChevronRight class="h-4 w-4" :stroke-width="1.75" />
        </button>
      </div>
    </template>
  </div>
</template>
