<script setup lang="ts">
import { Building2, Plus, ShieldCheck } from "lucide-vue-next";
import { reactive, ref } from "vue";
import { api, ApiError } from "../api/client";
import StatusBadge from "../components/StatusBadge.vue";
import { useAppStore } from "../stores/app";
import { formatDateTime } from "../utils/format";

const { state, activeCompany, loadCompanies, selectCompany } = useAppStore();

const showForm = ref(false);
const submitting = ref(false);
const errorMsg = ref<string | null>(null);
const successMsg = ref<string | null>(null);

const form = reactive({
  ruc: "",
  razon_social: "",
  client_id: "",
  client_secret: "",
  usuario_sol: "",
  clave_sol: "",
});

async function onCreate(): Promise<void> {
  errorMsg.value = null;
  successMsg.value = null;
  submitting.value = true;
  try {
    const created = await api.createCompany({ ...form });
    await loadCompanies();
    selectCompany(created.id);
    successMsg.value = `Empresa ${created.ruc} registrada con credenciales cifradas.`;
    form.ruc = "";
    form.razon_social = "";
    form.client_id = "";
    form.client_secret = "";
    form.usuario_sol = "";
    form.clave_sol = "";
    showForm.value = false;
  } catch (err) {
    errorMsg.value = err instanceof ApiError ? err.message : "No se pudo registrar la empresa.";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-lg font-semibold">Empresas registradas</h2>
        <p class="text-xs text-[var(--text-secondary)]">
          Las credenciales SOL y OAuth2 se cifran con Fernet en el servidor y nunca se exponen en la API.
        </p>
      </div>
      <button
        type="button"
        class="btn-primary inline-flex items-center gap-2 px-4 text-sm font-medium"
        @click="showForm = !showForm"
      >
        <Plus class="h-4 w-4" :stroke-width="1.75" />
        Nueva empresa
      </button>
    </div>

    <div
      v-if="successMsg"
      class="rounded-lg border border-emerald-200 bg-[var(--status-success-bg)] px-4 py-3 text-sm text-[var(--status-success)]"
    >
      {{ successMsg }}
    </div>

    <!-- Formulario nueva empresa -->
    <form
      v-if="showForm"
      class="surface-card space-y-4 p-5"
      @submit.prevent="onCreate"
    >
      <div class="flex items-center gap-2 border-b border-[var(--border-subtle)] pb-3">
        <ShieldCheck class="h-5 w-5 text-[var(--accent-primary)]" :stroke-width="1.75" />
        <h3 class="text-sm font-semibold">Registrar empresa con credenciales SUNAT cifradas</h3>
      </div>

      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label for="f-ruc" class="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
            RUC (11 dígitos, módulo 11)
          </label>
          <input
            id="f-ruc"
            v-model="form.ruc"
            type="text"
            inputmode="numeric"
            maxlength="11"
            required
            class="font-mono-data w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label for="f-razon" class="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
            Razón social
          </label>
          <input
            id="f-razon"
            v-model="form.razon_social"
            type="text"
            required
            class="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label for="f-cid" class="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
            SUNAT Client ID
          </label>
          <input
            id="f-cid"
            v-model="form.client_id"
            type="text"
            required
            class="font-mono-data w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label for="f-csec" class="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
            SUNAT Client Secret
          </label>
          <input
            id="f-csec"
            v-model="form.client_secret"
            type="password"
            required
            class="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label for="f-user" class="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
            Usuario SOL (sin RUC)
          </label>
          <input
            id="f-user"
            v-model="form.usuario_sol"
            type="text"
            required
            class="font-mono-data w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label for="f-pass" class="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
            Clave SOL
          </label>
          <input
            id="f-pass"
            v-model="form.clave_sol"
            type="password"
            required
            class="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
          />
        </div>
      </div>

      <p
        v-if="errorMsg"
        role="alert"
        class="rounded-md border border-red-200 bg-[var(--status-danger-bg)] px-3 py-2 text-xs text-[var(--status-danger)]"
      >
        {{ errorMsg }}
      </p>

      <div class="flex justify-end gap-2">
        <button type="button" class="btn-secondary px-4 text-sm font-medium" @click="showForm = false">
          Cancelar
        </button>
        <button type="submit" class="btn-primary px-4 text-sm font-medium" :disabled="submitting">
          {{ submitting ? "Guardando..." : "Guardar empresa" }}
        </button>
      </div>
    </form>

    <!-- Listado -->
    <div v-if="state.companies.length === 0" class="surface-card flex flex-col items-center p-10 text-center">
      <Building2 class="mb-2 h-8 w-8 text-[var(--text-secondary)]" :stroke-width="1.5" />
      <p class="text-sm font-medium">Aún no hay empresas registradas</p>
    </div>

    <div v-else class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <button
        v-for="c in state.companies"
        :key="c.id"
        type="button"
        class="surface-card p-4 text-left transition-colors"
        :class="
          activeCompany?.id === c.id
            ? 'border-[var(--accent-primary)] ring-1 ring-[var(--accent-primary)]'
            : 'hover:border-slate-300'
        "
        @click="selectCompany(c.id)"
      >
        <div class="flex items-start justify-between gap-2">
          <span class="font-mono-data text-sm font-semibold">{{ c.ruc }}</span>
          <StatusBadge :status="c.activo ? 'ACTIVA' : 'INACTIVA'" />
        </div>
        <p class="mt-1.5 text-sm font-medium text-[var(--text-primary)]">{{ c.razon_social }}</p>
        <div class="mt-3 space-y-1 border-t border-[var(--border-subtle)] pt-2.5 text-xs text-[var(--text-secondary)]">
          <div class="flex items-center justify-between">
            <span>Credenciales SUNAT</span>
            <StatusBadge :status="c.credenciales_configuradas ? 'OK' : 'ERROR'" />
          </div>
          <div class="flex items-center justify-between">
            <span>Último sync SIRE</span>
            <span class="tabular-nums">
              {{ c.ultimo_sync_fecha ? formatDateTime(c.ultimo_sync_fecha) : "Sin sync" }}
            </span>
          </div>
          <div class="flex items-center justify-between">
            <span>Rol / Errores</span>
            <span class="tabular-nums">
              {{ c.rol_usuario || "—" }} · {{ c.errores_recientes }} err.
            </span>
          </div>
        </div>
        <p class="mt-2.5 text-xs font-medium text-[var(--accent-primary)]">
          {{ activeCompany?.id === c.id ? "Empresa activa" : "Seleccionar empresa" }}
        </p>
      </button>
    </div>
  </div>
</template>
