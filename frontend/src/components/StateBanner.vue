<script setup lang="ts">
import { AlertCircle, RefreshCw } from "lucide-vue-next";

defineProps<{
  message: string;
}>();

defineEmits<{
  retry: [];
}>();
</script>

<template>
  <div
    role="alert"
    class="flex flex-col gap-3 rounded-lg border border-red-200 bg-[var(--status-danger-bg)] p-4 sm:flex-row sm:items-center sm:justify-between"
  >
    <div class="flex items-start gap-3">
      <AlertCircle class="mt-0.5 h-5 w-5 shrink-0 text-[var(--status-danger)]" :stroke-width="1.75" />
      <p class="text-sm text-[var(--status-danger)]">{{ message }}</p>
    </div>
    <button
      type="button"
      class="btn-secondary inline-flex items-center justify-center gap-2 px-3 text-sm font-medium shrink-0"
      @click="$emit('retry')"
    >
      <RefreshCw class="h-4 w-4" :stroke-width="1.75" />
      Reintentar
    </button>
  </div>
</template>
