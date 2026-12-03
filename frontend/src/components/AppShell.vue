<script setup lang="ts">
import {
  BellRing,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  FileSpreadsheet,
  FileText,
  Globe,
  LayoutDashboard,
  LogOut,
  MoreHorizontal,
  Receipt,
  X,
} from "lucide-vue-next";
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";
import { useRoutePrefetch } from "../composables/useQueries";
import { useAppStore } from "../stores/app";

const route = useRoute();
const router = useRouter();
const { state, activeCompany, selectCompany, setPeriodo, logout } = useAppStore();
const { prefetchForPath } = useRoutePrefetch();
const mobileMoreOpen = ref(false);

const navItems = [
  { to: "/app", label: "Resumen", shortLabel: "Resumen", icon: LayoutDashboard },
  { to: "/app/comprobantes", label: "Comprobantes SIRE", shortLabel: "SIRE", icon: FileText },
  { to: "/app/vouchers", label: "Vouchers", shortLabel: "Vouchers", icon: Receipt },
  { to: "/app/revision", label: "Revisión Manual", shortLabel: "Revisión", icon: ClipboardCheck },
  { to: "/app/conciliaciones", label: "Conciliaciones", shortLabel: "Cruces", icon: CheckCircle2 },
  { to: "/app/alertas", label: "Alertas y Fallos", shortLabel: "Alertas", icon: BellRing },
  { to: "/app/empresas", label: "Empresas", shortLabel: "Empresas", icon: Building2 },
];

function onCompanyChange(event: Event): void {
  const target = event.target as HTMLSelectElement;
  const id = Number(target.value);
  if (id) selectCompany(id);
}

function onPeriodoChange(event: Event): void {
  const target = event.target as HTMLInputElement;
  setPeriodo(target.value.replace(/\D/g, "").slice(0, 6));
}

function downloadExcel(): void {
  if (!activeCompany.value) return;
  const url = api.excelReportUrl(activeCompany.value.id, {
    periodo: state.periodo || undefined,
  });
  window.open(url, "_blank", "noopener");
}

async function handleLogout(): Promise<void> {
  await logout();
  await router.push("/login");
}
</script>

<template>
  <div class="flex min-h-[100dvh] bg-[var(--bg-canvas)] text-[var(--text-primary)]">
    <!-- Sidebar Desktop -->
    <aside
      class="hidden w-60 shrink-0 flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] md:flex"
    >
      <div class="flex items-center gap-3 border-b border-[var(--border-subtle)] px-4 py-3.5">
        <RouterLink to="/" class="flex min-w-0 items-center gap-3" title="Volver al sitio web">
          <img
            src="/logo-jyt.jpg"
            alt="JyT Estudio Contable"
            width="36"
            height="36"
            fetchpriority="high"
            class="h-9 w-9 shrink-0 rounded-md border border-[var(--border-subtle)] bg-white object-contain"
          />
          <div class="min-w-0">
            <p class="font-display truncate text-sm font-semibold text-[var(--text-primary)]">
              JyT Estudio Contable
            </p>
            <p class="text-[11px] font-medium tracking-wider text-[var(--text-secondary)] uppercase">
              SunatAuto V1
            </p>
          </div>
        </RouterLink>
      </div>

      <!-- Selector multi-empresa -->
      <div class="border-b border-[var(--border-subtle)] p-4">
        <label
          for="company-select"
          class="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]"
        >
          Empresa activa
        </label>
        <select
          id="company-select"
          class="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-2 text-sm text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
          :value="activeCompany?.id ?? ''"
          :disabled="state.companies.length === 0"
          @change="onCompanyChange"
        >
          <option v-if="state.companies.length === 0" value="">Sin empresas</option>
          <option v-for="c in state.companies" :key="c.id" :value="c.id">
            {{ c.ruc }} · {{ c.razon_social }}
          </option>
        </select>
      </div>

      <nav class="flex-1 space-y-1 p-3" aria-label="Navegación principal">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="flex min-h-[44px] items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors"
          :class="
            route.path === item.to
              ? 'bg-[var(--accent-soft)] text-[var(--accent-primary)]'
              : 'text-[var(--text-secondary)] hover:bg-[var(--bg-canvas)] hover:text-[var(--text-primary)]'
          "
          @mouseenter="prefetchForPath(item.to, activeCompany?.id ?? null)"
          @focus="prefetchForPath(item.to, activeCompany?.id ?? null)"
        >
          <component :is="item.icon" class="h-4 w-4 shrink-0" :stroke-width="1.75" />
          <span class="truncate">{{ item.label }}</span>
        </RouterLink>
      </nav>

      <div class="border-t border-[var(--border-subtle)] p-3">
        <div class="mb-2 flex items-center justify-between gap-2 px-3">
          <div class="min-w-0">
            <p class="truncate text-xs font-medium text-[var(--text-primary)]">
              {{ state.user?.username }}
            </p>
            <p class="truncate text-[11px] text-[var(--text-secondary)]">
              {{ activeCompany?.rol_usuario ? `Rol ${activeCompany.rol_usuario}` : "Sesión autenticada" }}
            </p>
          </div>
        </div>
        <RouterLink
          to="/"
          class="flex min-h-[40px] w-full items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-canvas)] hover:text-[var(--text-primary)]"
        >
          <Globe class="h-3.5 w-3.5" :stroke-width="1.75" />
          Sitio web público
        </RouterLink>
        <button
          type="button"
          class="flex min-h-[44px] w-full items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-canvas)] hover:text-[var(--status-danger)]"
          @click="handleLogout"
        >
          <LogOut class="h-4 w-4" :stroke-width="1.75" />
          Cerrar sesión
        </button>
      </div>
    </aside>

    <!-- Main Column -->
    <div class="flex min-w-0 flex-1 flex-col">
      <!-- Top Bar -->
      <header
        class="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-3 md:px-6"
      >
        <div class="flex min-w-0 items-center gap-3">
          <div class="min-w-0">
            <h1 class="truncate text-base font-semibold text-[var(--text-primary)]">
              {{ activeCompany ? activeCompany.razon_social : "Sin empresa seleccionada" }}
            </h1>
            <p v-if="activeCompany" class="font-mono-data text-xs text-[var(--text-secondary)]">
              RUC {{ activeCompany.ruc }}
            </p>
          </div>
        </div>

        <div class="flex items-center gap-2">
          <!-- Selector móvil de empresa -->
          <select
            aria-label="Seleccionar empresa"
            class="max-w-[140px] rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-2 text-sm md:hidden"
            :value="activeCompany?.id ?? ''"
            @change="onCompanyChange"
          >
            <option v-for="c in state.companies" :key="c.id" :value="c.id">
              {{ c.ruc }}
            </option>
          </select>

          <input
            type="text"
            inputmode="numeric"
            maxlength="6"
            placeholder="Periodo YYYYMM"
            aria-label="Filtrar por periodo YYYYMM"
            :value="state.periodo"
            class="font-mono-data w-36 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-2 text-sm text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
            @input="onPeriodoChange"
          />

          <button
            type="button"
            class="btn-primary inline-flex items-center gap-2 px-3.5 text-sm font-medium"
            :disabled="!activeCompany"
            @click="downloadExcel"
          >
            <FileSpreadsheet class="h-4 w-4 shrink-0" :stroke-width="1.75" />
            <span class="hidden sm:inline">Exportar Excel</span>
          </button>
        </div>
      </header>

      <!-- Page Content -->
      <main class="flex-1 p-4 pb-24 md:p-6 md:pb-8">
        <slot />
      </main>
    </div>

    <!-- Bottom Tab Bar (Móvil) -->
    <nav
      aria-label="Navegación móvil"
      class="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1 pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      <RouterLink
        v-for="item in navItems.slice(0, 4)"
        :key="item.to"
        :to="item.to"
        class="flex min-h-[52px] min-w-[48px] flex-1 flex-col items-center justify-center gap-0.5 px-1 text-[11px] font-medium"
        :class="
          route.path === item.to ? 'text-[var(--accent-primary)]' : 'text-[var(--text-secondary)]'
        "
        @click="mobileMoreOpen = false"
      >
        <component :is="item.icon" class="h-5 w-5" :stroke-width="1.75" />
        <span class="truncate">{{ item.shortLabel }}</span>
      </RouterLink>

      <button
        type="button"
        class="flex min-h-[52px] min-w-[48px] flex-1 flex-col items-center justify-center gap-0.5 px-1 text-[11px] font-medium"
        :class="
          mobileMoreOpen ||
          ['/app/conciliaciones', '/app/alertas', '/app/empresas'].includes(route.path)
            ? 'text-[var(--accent-primary)]'
            : 'text-[var(--text-secondary)]'
        "
        :aria-expanded="mobileMoreOpen"
        aria-label="Más secciones"
        @click="mobileMoreOpen = !mobileMoreOpen"
      >
        <MoreHorizontal class="h-5 w-5" :stroke-width="1.75" />
        <span>Más</span>
      </button>
    </nav>

    <!-- Bottom Sheet Móvil ("Más") -->
    <div
      v-if="mobileMoreOpen"
      class="fixed inset-0 z-40 flex items-end bg-slate-900/40 md:hidden"
      @click.self="mobileMoreOpen = false"
    >
      <div
        class="w-full rounded-t-xl border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]"
      >
        <div class="mb-3 flex items-center justify-between">
          <div>
            <p class="text-sm font-semibold text-[var(--text-primary)]">{{ state.user?.username }}</p>
            <p class="text-xs text-[var(--text-secondary)]">Más módulos y sesión</p>
          </div>
          <button
            type="button"
            class="btn-secondary inline-flex h-11 w-11 items-center justify-center"
            aria-label="Cerrar menú"
            @click="mobileMoreOpen = false"
          >
            <X class="h-4 w-4" :stroke-width="1.75" />
          </button>
        </div>

        <div class="space-y-1">
          <RouterLink
            v-for="item in navItems.slice(4)"
            :key="item.to"
            :to="item.to"
            class="flex min-h-[44px] items-center gap-3 rounded-md px-3 py-2 text-sm font-medium"
            :class="
              route.path === item.to
                ? 'bg-[var(--accent-soft)] text-[var(--accent-primary)]'
                : 'text-[var(--text-primary)]'
            "
            @click="mobileMoreOpen = false"
          >
            <component :is="item.icon" class="h-4 w-4 shrink-0" :stroke-width="1.75" />
            <span>{{ item.label }}</span>
          </RouterLink>

          <RouterLink
            to="/"
            class="flex min-h-[44px] items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-[var(--text-secondary)]"
            @click="mobileMoreOpen = false"
          >
            <Globe class="h-4 w-4 shrink-0" :stroke-width="1.75" />
            <span>Sitio web público</span>
          </RouterLink>

          <button
            type="button"
            class="flex min-h-[44px] w-full items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-[var(--status-danger)]"
            @click="mobileMoreOpen = false; handleLogout()"
          >
            <LogOut class="h-4 w-4 shrink-0" :stroke-width="1.75" />
            <span>Cerrar sesión</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
