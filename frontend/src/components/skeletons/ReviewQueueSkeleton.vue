<template>
  <div class="grid grid-cols-1 gap-4 lg:grid-cols-12" aria-busy="true" aria-label="Cargando cola de revisión">
    <!-- Lista izquierda -->
    <div class="space-y-2 lg:col-span-4">
      <div v-for="n in 4" :key="n" class="surface-card space-y-2.5 p-4 animate-pulse">
        <div class="flex items-center justify-between">
          <div class="h-3.5 w-24 rounded bg-slate-200" />
          <div class="h-5 w-16 rounded-full bg-slate-100" />
        </div>
        <div class="h-3 w-40 rounded bg-slate-100" />
        <div class="h-4 w-28 rounded bg-slate-200" />
      </div>
    </div>

    <!-- Detalle derecho -->
    <div class="surface-card space-y-5 p-5 animate-pulse lg:col-span-8">
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
        <div class="space-y-2">
          <div class="h-4 w-44 rounded bg-slate-200" />
          <div class="h-3 w-64 rounded bg-slate-100" />
        </div>
        <div class="h-6 w-24 rounded bg-slate-200" />
      </div>

      <div class="space-y-3">
        <div class="h-3 w-36 rounded bg-slate-200" />
        <div v-for="c in 2" :key="c" class="rounded-lg border border-[var(--border-subtle)] p-4">
          <div class="flex items-center justify-between">
            <div class="h-3.5 w-32 rounded bg-slate-200" />
            <div class="h-5 w-20 rounded bg-slate-100" />
          </div>
          <div class="mt-3 flex flex-wrap items-center gap-3">
            <div class="h-10 w-36 rounded-md bg-slate-100" />
            <div class="h-10 w-28 rounded-md bg-slate-200" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
