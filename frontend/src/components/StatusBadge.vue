<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  status: string;
}>();

const tone = computed(() => {
  const s = props.status.toUpperCase();
  if (["CONCILIADO", "OK", "VIGENTE", "ACTIVA", "INGRESO"].includes(s)) {
    return "bg-[var(--status-success-bg)] text-[var(--status-success)] border-emerald-200";
  }
  if (["PARCIAL", "REVISION_MANUAL", "ADVERTENCIA", "RUNNING", "PENDIENTE"].includes(s)) {
    return "bg-[var(--status-warning-bg)] text-[var(--status-warning)] border-amber-200";
  }
  if (["ERROR", "ANULADO", "RECHAZADO", "EGRESO", "ANULADA"].includes(s)) {
    return "bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-red-200";
  }
  return "bg-slate-100 text-[var(--text-secondary)] border-[var(--border-subtle)]";
});

const label = computed(() => props.status.replace(/_/g, " "));
</script>

<template>
  <span
    class="inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium tracking-tight whitespace-nowrap"
    :class="tone"
  >
    {{ label }}
  </span>
</template>
