<script setup lang="ts">
import { ChevronLeft, ChevronRight, FileSpreadsheet, FileText, Search, X } from "lucide-vue-next";
import { computed, onUnmounted, ref, watch } from "vue";
import { api, ApiError, isAbortError } from "../api/client";
import StateBanner from "../components/StateBanner.vue";
import StatusBadge from "../components/StatusBadge.vue";
import TableSkeleton from "../components/skeletons/TableSkeleton.vue";
import { useAppStore } from "../stores/app";
import type { Comprobante } from "../types/api";
import { formatMoney, isNonZeroDecimal } from "../utils/format";

const { state, activeCompany } = useAppStore();

const items = ref<Comprobante[]>([]);
const totalCount = ref(0);
const page = ref(1);
const pageSize = 50;
const selected = ref<Comprobante | null>(null);
const loading = ref(false);
const errorMsg = ref<string | null>(null);

const registro = ref("");
const estadoPago = ref("");
const moneda = ref("");
const q = ref("");
let controller: AbortController | null = null;

const totalPages = computed(() => Math.max(1, Math.ceil(totalCount.value / pageSize)));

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
    const res = await api.listComprobantes(
      activeCompany.value.id,
      {
        registro: registro.value || undefined,
        periodo: state.periodo || undefined,
        estado_pago: estadoPago.value || undefined,
        moneda: moneda.value || undefined,
        q: q.value || undefined,
        page: page.value,
        page_size: pageSize,
      },
      controller.signal
    );
    items.value = res.results;
    totalCount.value = res.count;
  } catch (err) {
    if (isAbortError(err)) return;
    errorMsg.value = err instanceof ApiError ? err.message : "Error cargando comprobantes SIRE.";
  } finally {
    loading.value = false;
  }
}

function downloadFilteredExcel(): void {
  if (!activeCompany.value) return;
  const url = api.excelReportUrl(activeCompany.value.id, {
    periodo: state.periodo || undefined,
    registro: registro.value || undefined,
    estado_pago: estadoPago.value || undefined,
    moneda: moneda.value || undefined,
  });
  window.open(url, "_blank", "noopener");
}

watch(
  [() => activeCompany.value?.id, () => state.periodo, registro, estadoPago, moneda],
  () => {
    selected.value = null;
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
onUnmounted(() => controller?.abort());
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 class="text-lg font-semibold">Comprobantes SUNAT SIRE</h2>
        <p class="tabular-nums text-xs text-[var(--text-secondary)]">
          {{ totalCount }} registro(s) · Página {{ page }} de {{ totalPages }}
        </p>
      </div>
      <button
        type="button"
        class="btn-secondary inline-flex items-center gap-2 px-3 text-xs font-medium"
        :disabled="!activeCompany"
        @click="downloadFilteredExcel"
      >
        <FileSpreadsheet class="h-4 w-4" :stroke-width="1.75" />
        Exportar con filtros
      </button>
    </div>

    <form class="surface-card flex flex-wrap items-center gap-2 p-3" @submit.prevent="page = 1; load()">
      <div class="relative min-w-[200px] flex-1">
        <Search
          class="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--text-secondary)]"
          :stroke-width="1.75"
        />
        <input
          v-model="q"
          type="search"
          placeholder="Buscar por serie, número, RUC o razón social..."
          class="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] py-2 pr-3 pl-9 text-sm focus:border-[var(--accent-primary)] focus:outline-none"
        />
      </div>

      <select
        v-model="registro"
        aria-label="Filtrar registro"
        class="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
      >
        <option value="">RCE + RVIE</option>
        <option value="VENTA">RVIE (Ventas)</option>
        <option value="COMPRA">RCE (Compras)</option>
      </select>

      <select
        v-model="estadoPago"
        aria-label="Filtrar estado de pago"
        class="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
      >
        <option value="">Todos los estados</option>
        <option value="PENDIENTE">Pendiente</option>
        <option value="PARCIAL">Parcial</option>
        <option value="CONCILIADO">Conciliado</option>
        <option value="ANULADO">Anulado</option>
      </select>

      <select
        v-model="moneda"
        aria-label="Filtrar moneda"
        class="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
      >
        <option value="">PEN + USD</option>
        <option value="PEN">PEN</option>
        <option value="USD">USD</option>
      </select>

      <button type="submit" class="btn-secondary px-3.5 text-sm font-medium">Buscar</button>
    </form>

    <StateBanner v-if="errorMsg" :message="errorMsg" @retry="load" />

    <TableSkeleton v-if="loading" :rows="6" :columns="6" />

    <div v-else-if="items.length === 0" class="surface-card flex flex-col items-center p-10 text-center">
      <FileText class="mb-2 h-8 w-8 text-[var(--text-secondary)]" :stroke-width="1.5" />
      <p class="text-sm font-medium">Sin comprobantes para los filtros actuales</p>
      <p class="mt-1 text-xs text-[var(--text-secondary)]">
        Sincroniza el SIRE desde Resumen o limpia los filtros.
      </p>
    </div>

    <template v-else>
      <div class="surface-card hidden overflow-x-auto md:block">
        <table class="w-full border-collapse text-left text-sm">
          <thead>
            <tr class="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs text-[var(--text-secondary)]">
              <th class="px-4 py-2.5 font-medium">Comprobante</th>
              <th class="px-4 py-2.5 font-medium">Libro</th>
              <th class="px-4 py-2.5 font-medium">Emisión</th>
              <th class="px-4 py-2.5 font-medium">Contraparte</th>
              <th class="px-4 py-2.5 text-right font-medium">Importe</th>
              <th class="px-4 py-2.5 text-right font-medium">NC (07)</th>
              <th class="px-4 py-2.5 text-right font-medium">Saldo Pend.</th>
              <th class="px-4 py-2.5 font-medium">Estado</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[var(--border-subtle)]">
            <tr
              v-for="c in items"
              :key="c.id"
              class="cursor-pointer transition-colors hover:bg-[var(--bg-canvas)]"
              @click="selected = c"
            >
              <td class="px-4 py-2.5">
                <span class="font-mono-data text-xs font-semibold">{{ c.tipo_comprobante }} {{ c.referencia }}</span>
              </td>
              <td class="px-4 py-2.5 text-xs text-[var(--text-secondary)]">{{ c.registro }}</td>
              <td class="tabular-nums px-4 py-2.5 text-xs">{{ c.fecha_emision }}</td>
              <td class="max-w-[220px] px-4 py-2.5">
                <p class="truncate text-xs font-medium">{{ c.razon_social_contraparte || "—" }}</p>
                <p class="font-mono-data text-[11px] text-[var(--text-secondary)]">{{ c.ruc_contraparte }}</p>
              </td>
              <td class="tabular-nums px-4 py-2.5 text-right font-medium">
                {{ formatMoney(c.importe_total, c.moneda) }}
              </td>
              <td class="tabular-nums px-4 py-2.5 text-right text-xs text-[var(--text-secondary)]">
                {{ isNonZeroDecimal(c.notas_credito) ? "-" + formatMoney(c.notas_credito, c.moneda) : "—" }}
              </td>
              <td class="tabular-nums px-4 py-2.5 text-right font-semibold">
                {{ formatMoney(c.saldo_pendiente, c.moneda) }}
              </td>
              <td class="px-4 py-2.5"><StatusBadge :status="c.estado_pago" /></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="space-y-2.5 md:hidden">
        <button
          v-for="c in items"
          :key="c.id"
          type="button"
          class="surface-card block w-full p-4 text-left"
          @click="selected = c"
        >
          <div class="flex items-start justify-between gap-2">
            <span class="font-mono-data text-sm font-semibold">{{ c.tipo_comprobante }} {{ c.referencia }}</span>
            <StatusBadge :status="c.estado_pago" />
          </div>
          <p class="mt-1 truncate text-xs text-[var(--text-secondary)]">
            {{ c.razon_social_contraparte || c.ruc_contraparte }}
          </p>
          <div class="mt-3 flex items-baseline justify-between border-t border-[var(--border-subtle)] pt-2">
            <span class="tabular-nums text-xs text-[var(--text-secondary)]">{{ c.fecha_emision }}</span>
            <span class="tabular-nums text-sm font-semibold">
              Saldo: {{ formatMoney(c.saldo_pendiente, c.moneda) }}
            </span>
          </div>
        </button>
      </div>

      <!-- Paginación servidor -->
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

    <!-- Drawer lateral de detalle (con detracción, retención y percepción desglosadas sin float) -->
    <div
      v-if="selected"
      class="fixed inset-0 z-40 flex justify-end bg-slate-900/30"
      @click.self="selected = null"
    >
      <div class="flex h-full w-full max-w-md flex-col bg-[var(--bg-surface)] p-5 shadow-lg">
        <div class="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
          <div>
            <p class="font-mono-data text-sm font-semibold">
              {{ selected.tipo_comprobante }} · {{ selected.referencia }}
            </p>
            <p class="text-xs text-[var(--text-secondary)]">
              {{ selected.registro }} · Periodo {{ selected.periodo }}
            </p>
          </div>
          <button
            type="button"
            aria-label="Cerrar detalle"
            class="flex h-10 w-10 items-center justify-center rounded-md hover:bg-[var(--bg-canvas)]"
            @click="selected = null"
          >
            <X class="h-5 w-5" :stroke-width="1.75" />
          </button>
        </div>

        <dl class="mt-4 flex-1 space-y-2.5 overflow-y-auto text-sm">
          <div class="flex justify-between gap-2">
            <dt class="text-[var(--text-secondary)]">Contraparte</dt>
            <dd class="text-right font-medium">{{ selected.razon_social_contraparte || "—" }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">RUC</dt>
            <dd class="font-mono-data">{{ selected.ruc_contraparte || "—" }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Emisión / Vencimiento</dt>
            <dd class="tabular-nums">
              {{ selected.fecha_emision }} / {{ selected.fecha_vencimiento || "—" }}
            </dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Estado SUNAT</dt>
            <dd><StatusBadge :status="selected.estado_sunat" /></dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Estado Pago</dt>
            <dd><StatusBadge :status="selected.estado_pago" /></dd>
          </div>
          <hr class="border-[var(--border-subtle)]" />
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Base imponible / IGV</dt>
            <dd class="tabular-nums text-xs">
              {{ formatMoney(selected.base_imponible, selected.moneda) }} /
              {{ formatMoney(selected.igv, selected.moneda) }}
            </dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Importe total</dt>
            <dd class="tabular-nums font-medium">{{ formatMoney(selected.importe_total, selected.moneda) }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Notas de Crédito (07)</dt>
            <dd class="tabular-nums">-{{ formatMoney(selected.notas_credito, selected.moneda) }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Detracción (SPOT)</dt>
            <dd class="tabular-nums">-{{ formatMoney(selected.monto_detraccion, selected.moneda) }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Retención IGV</dt>
            <dd class="tabular-nums">-{{ formatMoney(selected.monto_retencion, selected.moneda) }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Percepción</dt>
            <dd class="tabular-nums">+{{ formatMoney(selected.monto_percepcion, selected.moneda) }}</dd>
          </div>
          <div class="flex justify-between border-t border-[var(--border-subtle)] pt-2">
            <dt class="text-[var(--text-secondary)]">Importe exigible</dt>
            <dd class="tabular-nums font-medium">{{ formatMoney(selected.importe_exigible, selected.moneda) }}</dd>
          </div>
          <div class="flex justify-between">
            <dt class="text-[var(--text-secondary)]">Total pagado</dt>
            <dd class="tabular-nums text-[var(--status-success)]">
              {{ formatMoney(selected.total_pagado, selected.moneda) }}
            </dd>
          </div>
          <div class="flex justify-between border-t border-[var(--border-subtle)] pt-2 text-base font-semibold">
            <dt>Saldo pendiente</dt>
            <dd class="tabular-nums">{{ formatMoney(selected.saldo_pendiente, selected.moneda) }}</dd>
          </div>
        </dl>
      </div>
    </div>
  </div>
</template>
