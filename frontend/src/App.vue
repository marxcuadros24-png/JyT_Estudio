<script setup lang="ts">
import { computed, defineAsyncComponent } from "vue";
import { useRoute } from "vue-router";
import AppShellSkeleton from "./components/skeletons/AppShellSkeleton.vue";

const AppShell = defineAsyncComponent({
  loader: () => import("./components/AppShell.vue"),
  loadingComponent: AppShellSkeleton,
  delay: 120,
});

const route = useRoute();
const isPublicPage = computed(() => Boolean(route.meta.public));
</script>

<template>
  <RouterView v-if="isPublicPage" />
  <AppShell v-else>
    <RouterView />
  </AppShell>
</template>
