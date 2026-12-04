<script setup lang="ts">
import { computed, defineAsyncComponent, onErrorCaptured } from "vue";
import { useRoute, useRouter } from "vue-router";
import AppShellSkeleton from "./components/skeletons/AppShellSkeleton.vue";
import { reportGlobalError, useGlobalError } from "./stores/error";

const AppShell = defineAsyncComponent({
  loader: () => import("./components/AppShell.vue"),
  loadingComponent: AppShellSkeleton,
  delay: 120,
});

const route = useRoute();
const router = useRouter();
const { fatalError, clearGlobalError } = useGlobalError();
const isPublicPage = computed(() => Boolean(route.meta.public));

onErrorCaptured((err, _instance, info) => {
  reportGlobalError(err, info);
  return false;
});

function reloadApp(): void {
  window.location.reload();
}

async function goHome(): Promise<void> {
  clearGlobalError();
  await router.push("/");
}
</script>

<template>
  <div
    v-if="fatalError"
    role="alert"
    class="flex min-h-[100dvh] items-center justify-center bg-[var(--bg-canvas)] p-6 text-[var(--text-primary)]"
  >
    <div class="surface-card w-full max-w-md p-6 text-center">
      <h1 class="font-display text-lg font-semibold">Algo salió mal</h1>
      <p class="mt-2 text-sm text-[var(--text-secondary)]">
        {{ fatalError.message }}
      </p>
      <div class="mt-6 flex flex-wrap justify-center gap-2">
        <button type="button" class="btn-primary px-4 text-sm font-medium" @click="reloadApp">
          Recargar página
        </button>
        <button type="button" class="btn-secondary px-4 text-sm font-medium" @click="goHome">
          Ir al inicio
        </button>
      </div>
    </div>
  </div>
  <RouterView v-else-if="isPublicPage" />
  <AppShell v-else>
    <RouterView />
  </AppShell>
</template>
