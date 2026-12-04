<template>
  <div class="flex min-h-[100dvh] bg-[var(--bg-canvas)]" aria-busy="true" aria-label="Cargando consola">
    <aside class="hidden w-60 shrink-0 flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 md:flex">
      <div class="flex items-center gap-3 border-b border-[var(--border-subtle)] pb-4">
        <div class="h-9 w-9 animate-pulse rounded-md bg-slate-200" />
        <div class="flex-1 space-y-1.5">
          <div class="h-3.5 w-28 animate-pulse rounded bg-slate-200" />
          <div class="h-2.5 w-16 animate-pulse rounded bg-slate-100" />
        </div>
      </div>
      <div class="mt-4 h-10 w-full animate-pulse rounded-md bg-slate-100" />
      <div class="mt-6 space-y-2">
        <div v-for="n in 7" :key="n" class="h-10 w-full animate-pulse rounded-md bg-slate-100" />
      </div>
    </aside>

    <div class="flex min-w-0 flex-1 flex-col">
      <header class="flex h-16 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 md:px-6">
        <div class="space-y-1.5">
          <div class="h-4 w-44 animate-pulse rounded bg-slate-200" />
          <div class="h-3 w-28 animate-pulse rounded bg-slate-100" />
        </div>
        <div class="flex items-center gap-2">
          <div class="h-10 w-32 animate-pulse rounded-md bg-slate-100" />
          <div class="h-10 w-28 animate-pulse rounded-md bg-slate-200" />
        </div>
      </header>
      <main class="flex-1 space-y-4 p-4 md:p-6">
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div v-for="n in 4" :key="n" class="surface-card h-28 animate-pulse p-4">
            <div class="h-3 w-24 rounded bg-slate-200" />
            <div class="mt-4 h-7 w-32 rounded bg-slate-200" />
            <div class="mt-3 h-3 w-20 rounded bg-slate-100" />
          </div>
        </div>
        <div class="surface-card h-64 animate-pulse p-4" />
      </main>
    </div>
  </div>
</template>
