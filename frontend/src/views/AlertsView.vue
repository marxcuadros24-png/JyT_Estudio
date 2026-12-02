<script setup lang="ts">
import { BellRing, CheckCircle2, FileWarning } from "lucide-vue-next";
import { onUnmounted, ref, watch } from "vue";
import { api, ApiError, isAbortError } from "../api/client";
import StateBanner from "../components/StateBanner.vue";
import StatusBadge from "../components/StatusBadge.vue";
import { useAppStore } from "../stores/app";
import type { AlertsData } from "../types/api";
import { formatDateTime } from "../utils/format";

const { activeCompany } = useAppStore();

const data = ref<AlertsData | null>(null);
const loading = ref(false);
const errorMsg = ref<string | null>(null);
let controller: AbortController | null = null;

async function load(): Promise<void> {
  controller?.abort();
  data.value = null;
  if (!activeCompany.value) return;

  controller = new AbortController();
  loading.value = true;
  errorMsg.value = null;
  try {
    data.value = await api.getAlerts(activeCompany.value.id, controller.signal);
  } catch (err) {
    if (isAbortError(err)) return;
    errorMsg.value = err instanceof ApiError ? err.message : "Error cargando alertas y fallos.";
  } finally {
    loading.value = false;
  }
}

watch(() => activeCompany.value?.id, () => void load(), { immediate: true });
onUnmounted(() => controller?.abort());
</script>

<template>
  <div class="space-y-5">
    <div>
      <h2 class="text-lg font-semibold">Alertas y fallos del cliente</h2>
      <p class="text-xs text-[var(--text-secondary)]">
        Errores de sincronización SIRE, jobs con advertencias y archivos de vouchers rechazados por validación.
      </p>
    </div>

    <StateBanner v-if="errorMsg" :message="errorMsg" @retry="load" />

    <div v-if="loading" class="surface-card space-y-3 p-4">
      <div v-for="n in 4" :key="n" class="h-12 animate-pulse rounded bg-slate-100" />
    </div>

    <template v-else-if="data">
      <div
        v-if="data.failed_jobs.length === 0 && data.rejected_files.length === 0"
        class="surface-card flex flex-col items-center p-12 text-center"
      >
        <CheckCircle2 class="mb-2 h-9 w-9 text-[var(--status-success)]" :stroke-width="1.5" />
        <p class="text-sm font-semibold">Sin alertas pendientes</p>
        <p class="mt-1 text-xs text-[var(--text-secondary)]">
          Todos los jobs recientes y archivos de vouchers se procesaron sin fallos.
        </p>
      </div>

      <section v-if="data.failed_jobs.length > 0" class="surface-card overflow-hidden">
        <div class="flex items-center gap-2 border-b border-[var(--border-subtle)] px-4 py-3">
          <BellRing class="h-4 w-4 text-[var(--status-danger)]" :stroke-width="1.75" />
          <h3 class="text-sm font-semibold">Fallos y advertencias de jobs ({{ data.failed_jobs.length }})</h3>
        </div>
        <div class="divide-y divide-[var(--border-subtle)]">
          <div v-for="run in data.failed_jobs" :key="run.id" class="p-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="font-mono-data text-xs font-semibold">{{ run.job_name }} #{{ run.id }}</span>
                <StatusBadge :status="run.estado" />
              </div>
              <span class="tabular-nums text-xs text-[var(--text-secondary)]">
                {{ formatDateTime(run.iniciado_en) }}
              </span>
            </div>
            <p class="mt-2 whitespace-pre-wrap text-xs text-[var(--text-secondary)]">
              {{ run.detalle || "Sin detalle registrado." }}
            </p>
          </div>
        </div>
      </section>

      <section v-if="data.rejected_files.length > 0" class="surface-card overflow-hidden">
        <div class="flex items-center gap-2 border-b border-[var(--border-subtle)] px-4 py-3">
          <FileWarning class="h-4 w-4 text-[var(--status-warning)]" :stroke-width="1.75" />
          <h3 class="text-sm font-semibold">Archivos de vouchers rechazados ({{ data.rejected_files.length }})</h3>
        </div>
        <div class="divide-y divide-[var(--border-subtle)]">
          <div v-for="f in data.rejected_files" :key="f.id" class="p-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="font-mono-data text-xs font-semibold">{{ f.nombre }}</span>
              <span class="tabular-nums text-xs text-[var(--text-secondary)]">
                {{ formatDateTime(f.creado_en) }}
              </span>
            </div>
            <p class="mt-1 text-xs text-[var(--status-danger)]">
              {{ f.detalle_error || "Rechazado durante extracción o validación." }}
            </p>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>
