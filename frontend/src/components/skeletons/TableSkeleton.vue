<script setup lang="ts">
withDefaults(
  defineProps<{
    rows?: number;
    columns?: number;
  }>(),
  {
    rows: 5,
    columns: 5,
  }
);
</script>

<template>
  <div aria-busy="true" aria-label="Cargando registros">
    <!-- Tarjetas móviles -->
    <div class="space-y-2 md:hidden">
      <div v-for="r in rows" :key="`m-${r}`" class="surface-card space-y-2.5 p-4 animate-pulse">
        <div class="flex items-center justify-between gap-3">
          <div class="h-3.5 w-32 rounded bg-slate-200" />
          <div class="h-5 w-16 rounded-full bg-slate-100" />
        </div>
        <div class="h-3 w-48 rounded bg-slate-100" />
        <div class="flex items-center justify-between pt-1">
          <div class="h-3 w-24 rounded bg-slate-100" />
          <div class="h-4 w-20 rounded bg-slate-200" />
        </div>
      </div>
    </div>

    <!-- Tabla escritorio -->
    <div class="surface-card hidden overflow-hidden md:block">
      <div class="grid border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4 py-3" :style="{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }">
        <div v-for="c in columns" :key="`h-${c}`" class="h-3 w-20 animate-pulse rounded bg-slate-200" />
      </div>
      <div class="divide-y divide-[var(--border-subtle)]">
        <div
          v-for="r in rows"
          :key="`r-${r}`"
          class="grid items-center gap-4 px-4 py-3.5 animate-pulse"
          :style="{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }"
        >
          <div v-for="c in columns" :key="`c-${c}`" class="space-y-1.5">
            <div class="h-3.5 rounded bg-slate-200" :class="c === 1 ? 'w-28' : c === columns ? 'ml-auto w-20' : 'w-24'" />
            <div v-if="c <= 2" class="h-2.5 w-36 rounded bg-slate-100" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
