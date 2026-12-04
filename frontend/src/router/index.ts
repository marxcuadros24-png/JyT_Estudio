import { createRouter, createWebHistory } from "vue-router";
import { useAppStore } from "../stores/app";

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to) {
    if (to.hash) {
      return { el: to.hash, behavior: "smooth" };
    }
    return { top: 0 };
  },
  routes: [
    {
      path: "/",
      name: "landing",
      meta: { public: true },
      component: () => import("../views/LandingView.vue"),
    },
    {
      path: "/login",
      name: "login",
      meta: { public: true },
      component: () => import("../views/LoginView.vue"),
    },
    {
      path: "/app",
      name: "dashboard",
      component: () => import("../views/DashboardView.vue"),
    },
    {
      path: "/app/comprobantes",
      name: "comprobantes",
      component: () => import("../views/ComprobantesView.vue"),
    },
    {
      path: "/app/vouchers",
      name: "vouchers",
      component: () => import("../views/VouchersView.vue"),
    },
    {
      path: "/app/revision",
      name: "revision",
      component: () => import("../views/ReviewQueueView.vue"),
    },
    {
      path: "/app/conciliaciones",
      name: "conciliaciones",
      component: () => import("../views/AllocationsView.vue"),
    },
    {
      path: "/app/alertas",
      name: "alertas",
      component: () => import("../views/AlertsView.vue"),
    },
    {
      path: "/app/empresas",
      name: "empresas",
      component: () => import("../views/CompaniesView.vue"),
    },
  ],
});

router.beforeEach(async (to) => {
  const { state, initSession } = useAppStore();
  const isPublic = Boolean(to.meta.public);
  if (!state.authChecked) {
    if (to.name === "landing") {
      void initSession();
      return true;
    }
    await initSession();
  }
  if (!state.user && !isPublic) {
    return { name: "login" };
  }
  if (state.user && to.name === "login") {
    return { name: "dashboard" };
  }
  return true;
});

export default router;
