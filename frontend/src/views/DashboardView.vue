<script setup lang="ts">
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  Play,
  RefreshCw,
} from "lucide-vue-next";
import { computed, onUnmounted, ref, watch } from "vue";
import { api, ApiError, isAbortError } from "../api/client";
import StateBanner from "../components/StateBanner.vue";
import StatusBadge from "../components/StatusBadge.vue";
import { useAppStore } from "../stores/app";
import type { DashboardData, JobRun } from "../types/api";
import { formatDateTime, formatMoney } from "../utils/format";

const { state, activeCompany } = useAppStore();

const data = ref<DashboardData | null>(null);
const loading = ref(false);
const errorMsg = ref<string | null>(null);
const activeRun = ref<JobRun | null>(null);
const jobFeedback = ref<string | null>(null);

let loadController: AbortController | null = null;
let pollTimer: number | null = null;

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
  loadController?.abort();
  if (!activeCompany.value) {
    data.value = null;
    return;
  }
  loadController = new AbortController();
  loading.value = true;
  errorMsg.value = null;
  try {
    data.value = await api.getDashboard(
      activeCompany.value.id,
      state.periodo || undefined,
      loadController.signal
    );
  } catch (err) {
    if (isAbortError(err)) return;
    errorMsg.value = err instanceof ApiError ? err.message : "Error cargando resumen contable.";
  } finally {
    loading.value = false;
  }
}

async function trigger(job: "sire" | "vouchers" | "reconcile"): Promise<void> {
  if (!activeCompany.value || activeRun.value) return;
  const companyId = activeCompany.value.id;
  jobFeedback.value = null;
  errorMsg.value = null;
  try {
    const run = await api.triggerJob(
      companyId,
      job,
      state.periodo.length === 6 ? state.periodo : undefined
    );
    activeRun.value = run;
    startPolling(companyId, run.job_run_id ?? run.id);
  } catch (err) {
    errorMsg.value = err instanceof ApiError ? err.message : "No se pudo iniciar la tarea.";
  }
}

function startPolling(companyId: number, runId: number): void {
  stopPolling();
  pollTimer = window.setInterval(async () => {
    try {
      const updated = await api.getJobRun(companyId, runId);
      activeRun.value = updated;
      if (updated.estado !== "RUNNING") {
        stopPolling();
        activeRun.value = null;
        jobFeedback.value = `${updated.job_name}: ${updated.estado} (${updated.registros_procesados} registros) — ${updated.detalle ?? ""}`;
        await load();
      }
    } catch {
      stopPolling();
      activeRun.value = null;
    }
  }, 2000);
}

watch(
  [() => activeCompany.value?.id, () => state.periodo],
  () => {
    stopPolling();
    activeRun.value = null;
    data.value = null;
    jobFeedback.value = null;
    void load();
  },
  { immediate: true }
);

onUnmounted(() => {
  loadController?.abort();
  stopPolling();
});
</script>

<template>
  <div class="space-y-6">
    <div v-if="!activeCompany" class="surface-card flex flex-col items-center p-10 text-center">
      <Building2 class="mb-3 h-10 w-10 text-[var(--text-secondary)]" :stroke-width="1.5" />
      <h2 class="text-base font-semibold">No hay empresas asignadas</h2>
      <p class="mt-1 max-w-md text-sm text-[var(--text-secondary)]">
        Registra una empresa o solicita a un administrador que te asigne acceso.
      </p>
      <RouterLink to="/app/empresas" class="btn-primary mt-5 inline-flex items-center px-4 text-sm font-medium">
        Ir a Empresas
      </RouterLink>
    </div>

    <template v-else>
      <StateBanner v-if="errorMsg" :message="errorMsg" @retry="load" />

      <div
        v-if="activeRun"
        class="flex items-center gap-3 rounded-lg border border-amber-200 bg-[var(--status-warning-bg)] px-4 py-3 text-sm text-[var(--status-warning)]"
      >
        <RefreshCw class="h-4 w-4 animate-spin shrink-0" :stroke-width="1.75" />
        <span>
          Ejecutando <strong class="font-mono-data">{{ activeRun.job_name }}</strong> (#{{ activeRun.id }}) en segundo plano...
        </span>
      </div>

      <div
        v-if="jobFeedback"
        class="rounded-lg border border-emerald-200 bg-[var(--status-success-bg)] px-4 py-3 text-sm text-[var(--status-success)]"
      >
        {{ jobFeedback }}
      </div>

      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="font-display text-xl font-medium text-[var(--text-primary)]">Resumen operativo</h2>
          <p class="text-xs text-[var(--text-secondary)]">
            Saldos reales calculados en el servidor descontando Notas de Crédito (07), detracciones y retenciones.
          </p>
        </div>
        <div v-if="canWrite" class="flex flex-wrap gap-2">
          <button
            type="button"
            class="btn-secondary inline-flex items-center gap-2 px-3 text-sm font-medium"
            :disabled="activeRun !== null"
            @click="trigger('sire')"
          >
            <RefreshCw
              class="h-4 w-4"
              :class="{ 'animate-spin': activeRun?.job_name === 'sire_sync' }"
              :stroke-width="1.75"
            />
            Sync SIRE
          </button>
          <button
            type="button"
            class="btn-secondary inline-flex items-center gap-2 px-3 text-sm font-medium"
            :disabled="activeRun !== null"
            @click="trigger('reconcile')"
          >
            <Play class="h-4 w-4" :stroke-width="1.75" />
            Ejecutar conciliación
          </button>
        </div>
      </div>

      <div v-if="loading && !data" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div v-for="n in 4" :key="n" class="surface-card h-28 animate-pulse p-4">
          <div class="h-3 w-24 rounded bg-slate-200" />
          <div class="mt-4 h-7 w-36 rounded bg-slate-200" />
          <div class="mt-3 h-3 w-20 rounded bg-slate-100" />
        </div>
      </div>

      <div v-else-if="data" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div class="surface-card p-4">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-[var(--text-secondary)]">Conciliado (PEN)</span>
            <CheckCircle2 class="h-4 w-4 text-[var(--status-success)]" :stroke-width="1.75" />
          </div>
          <p class="font-display tabular-nums mt-2 text-2xl font-medium text-[var(--text-primary)]">
            {{ formatMoney(data.kpis.conciliado_pen, "PEN") }}
          </p>
          <p class="tabular-nums mt-1 text-xs text-[var(--text-secondary)]">
            {{ data.kpis.conciliaciones_activas }} cruce(s) · {{ formatMoney(data.kpis.conciliado_usd, "USD") }}
          </p>
        </div>

        <div class="surface-card p-4">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-[var(--text-secondary)]">Saldo pendiente (PEN)</span>
            <Clock class="h-4 w-4 text-[var(--accent-primary)]" :stroke-width="1.75" />
          </div>
          <p class="font-display tabular-nums mt-2 text-2xl font-medium text-[var(--text-primary)]">
            {{ formatMoney(data.kpis.pendiente_pen, "PEN") }}
          </p>
          <p class="tabular-nums mt-1 text-xs text-[var(--text-secondary)]">
            {{ data.kpis.pendientes_count }} comprobante(s) · {{ formatMoney(data.kpis.pendiente_usd, "USD") }}
          </p>
        </div>

        <RouterLink
          to="/app/revision"
          class="surface-card block p-4 transition-colors hover:border-[var(--accent-primary)]"
        >
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-[var(--text-secondary)]">Cola de Revisión</span>
            <AlertTriangle class="h-4 w-4 text-[var(--status-warning)]" :stroke-width="1.75" />
          </div>
          <p class="font-display tabular-nums mt-2 text-2xl font-medium text-[var(--text-primary)]">
            {{ data.kpis.review_queue_abiertos }}
          </p>
          <p class="mt-1 text-xs text-[var(--accent-primary)]">Ver casos pendientes</p>
        </RouterLink>

        <div class="surface-card p-4">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-[var(--text-secondary)]">Último sync SIRE</span>
            <StatusBadge
              v-if="data.kpis.ultimo_sync_sire"
              :status="data.kpis.ultimo_sync_sire.estado"
            />
          </div>
          <p class="tabular-nums mt-2 text-base font-semibold text-[var(--text-primary)]">
            {{
              data.kpis.ultimo_sync_sire
                ? formatDateTime(data.kpis.ultimo_sync_sire.iniciado_en)
                : "Sin ejecuciones"
            }}
          </p>
          <p class="tabular-nums mt-1 text-xs text-[var(--text-secondary)]">
            {{ data.kpis.vouchers_total }} voucher(s) registrados
          </p>
        </div>
      </div>

      <section v-if="data" class="surface-card overflow-hidden">
        <div class="border-b border-[var(--border-subtle)] px-4 py-3">
          <h3 class="text-sm font-semibold text-[var(--text-primary)]">Últimas ejecuciones de jobs</h3>
        </div>
        <div v-if="data.recent_jobs.length === 0" class="p-6 text-center text-sm text-[var(--text-secondary)]">
          Aún no hay ejecuciones registradas para esta empresa.
        </div>
        <template v-else>
          <!-- Tarjetas priorizadas en móvil -->
          <div class="divide-y divide-[var(--border-subtle)] md:hidden">
            <div v-for="run in data.recent_jobs" :key="`m-${run.id}`" class="space-y-1.5 p-4">
              <div class="flex items-center justify-between gap-2">
                <span class="font-mono-data text-xs font-semibold text-[var(--text-primary)]">
                  {{ run.job_name }}
                </span>
                <StatusBadge :status="run.estado" />
              </div>
              <div class="flex items-center justify-between text-xs text-[var(--text-secondary)]">
                <span class="tabular-nums">{{ formatDateTime(run.iniciado_en) }}</span>
                <span class="tabular-nums font-medium text-[var(--text-primary)]">
                  {{ run.registros_procesados }} reg.
                </span>
              </div>
              <p v-if="run.detalle" class="text-xs text-[var(--text-secondary)]">
                {{ run.detalle }}
              </p>
            </div>
          </div>

          <!-- Tabla en escritorio -->
          <div class="hidden overflow-x-auto md:block">
            <table class="w-full border-collapse text-left text-sm">
              <thead>
                <tr class="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs text-[var(--text-secondary)]">
                  <th class="px-4 py-2.5 font-medium">Job</th>
                  <th class="px-4 py-2.5 font-medium">Estado</th>
                  <th class="px-4 py-2.5 text-right font-medium">Registros</th>
                  <th class="px-4 py-2.5 font-medium">Inicio</th>
                  <th class="px-4 py-2.5 font-medium">Detalle</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-[var(--border-subtle)]">
                <tr v-for="run in data.recent_jobs" :key="run.id">
                  <td class="font-mono-data px-4 py-2.5 text-xs font-medium">{{ run.job_name }}</td>
                  <td class="px-4 py-2.5"><StatusBadge :status="run.estado" /></td>
                  <td class="tabular-nums px-4 py-2.5 text-right">{{ run.registros_procesados }}</td>
                  <td class="tabular-nums px-4 py-2.5 text-xs text-[var(--text-secondary)]">
                    {{ formatDateTime(run.iniciado_en) }}
                  </td>
                  <td class="max-w-md truncate px-4 py-2.5 text-xs text-[var(--text-secondary)]">
                    {{ run.detalle || "—" }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>
    </template>
  </div>
</template>
