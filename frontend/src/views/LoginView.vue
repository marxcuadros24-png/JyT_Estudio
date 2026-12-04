<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { useAppStore } from "../stores/app";

const router = useRouter();
const { login } = useAppStore();

const username = ref("");
const password = ref("");
const submitting = ref(false);
const errorMsg = ref<string | null>(null);

async function onSubmit(): Promise<void> {
  errorMsg.value = null;
  submitting.value = true;
  try {
    await login(username.value.trim(), password.value);
    await router.push("/app");
  } catch (err) {
    errorMsg.value =
      err instanceof ApiError ? err.message : "No se pudo conectar con el servidor.";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div class="grid min-h-[100dvh] grid-cols-1 bg-[var(--bg-canvas)] lg:grid-cols-12">
    <div class="flex flex-col justify-between p-6 sm:p-10 lg:col-span-5 lg:p-14">
      <RouterLink to="/" class="inline-flex min-h-[44px] items-center gap-3 self-start">
        <img
          src="/logo-jyt.webp"
          alt="JyT Estudio Contable"
          width="36"
          height="36"
          decoding="async"
          class="h-9 w-9 rounded-md border border-[var(--border-subtle)] bg-white object-contain"
        />
        <span class="font-display text-base font-medium text-[var(--text-primary)]">
          JyT Estudio Contable
        </span>
      </RouterLink>

      <div class="mx-auto my-10 w-full max-w-sm">
        <h1 class="font-display text-2xl font-medium text-[var(--text-primary)] sm:text-3xl">
          Ingresar a SunatAuto
        </h1>
        <p class="mt-2 text-sm text-[var(--text-secondary)]">
          Consola contable para sincronización SIRE, vouchers bancarios y conciliación.
        </p>

        <form class="mt-7 space-y-4" @submit.prevent="onSubmit">
          <div>
            <label for="username" class="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
              Usuario
            </label>
            <input
              id="username"
              v-model="username"
              type="text"
              autocomplete="username"
              required
              class="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
            />
          </div>

          <div>
            <label for="password" class="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
              Contraseña
            </label>
            <input
              id="password"
              v-model="password"
              type="password"
              autocomplete="current-password"
              required
              class="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
            />
          </div>

          <p
            v-if="errorMsg"
            role="alert"
            class="rounded-lg border border-red-200 bg-[var(--status-danger-bg)] px-3 py-2 text-xs text-[var(--status-danger)]"
          >
            {{ errorMsg }}
          </p>

          <button
            type="submit"
            class="btn-primary w-full px-4 text-sm font-medium"
            :disabled="submitting"
          >
            {{ submitting ? "Ingresando..." : "Iniciar sesión" }}
          </button>
        </form>
      </div>

      <div class="flex items-center justify-between text-xs text-[var(--text-secondary)]">
        <span>© 2026 JyT Estudio Contable</span>
        <RouterLink to="/" class="font-medium text-[var(--accent-primary)] hover:underline">
          Sitio web
        </RouterLink>
      </div>
    </div>

    <div class="hidden border-l border-[var(--border-subtle)] bg-[var(--bg-subtle)] lg:col-span-7 lg:block">
      <img
        src="/images/hero-office.webp"
        alt="Escritorio financiero de JyT Estudio Contable"
        width="1280"
        height="720"
        fetchpriority="high"
        decoding="async"
        class="h-full w-full object-cover"
      />
    </div>
  </div>
</template>
