<template>
  <div class="space-y-6" aria-busy="true" aria-label="Cargando resumen operativo">
    <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <div v-for="n in 4" :key="n" class="surface-card h-28 animate-pulse p-4">
        <div class="flex items-center justify-between">
          <div class="h-3 w-24 rounded bg-slate-200" />
          <div class="h-4 w-4 rounded-full bg-slate-100" />
        </div>
        <div class="mt-4 h-7 w-36 rounded bg-slate-200" />
        <div class="mt-3 h-3 w-28 rounded bg-slate-100" />
      </div>
    </div>

    <div class="surface-card overflow-hidden animate-pulse">
      <div class="border-b border-[var(--border-subtle)] px-4 py-3">
        <div class="h-4 w-44 rounded bg-slate-200" />
      </div>
      <div class="divide-y divide-[var(--border-subtle)]">
        <div v-for="n in 4" :key="n" class="flex items-center justify-between gap-4 px-4 py-3.5">
          <div class="h-3.5 w-28 rounded bg-slate-200" />
          <div class="h-5 w-16 rounded-full bg-slate-100" />
          <div class="h-3.5 w-24 rounded bg-slate-100" />
          <div class="hidden h-3.5 w-48 rounded bg-slate-100 md:block" />
        </div>
      </div>
    </div>
  </div>
</template>
