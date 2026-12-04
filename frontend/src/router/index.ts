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
      meta: {
        public: true,
        title: "JyT Estudio Contable — Contabilidad tributaria y SIRE en Lima",
        robots: "index, follow, max-image-preview:large",
      },
      component: () => import("../views/LandingView.vue"),
    },
    {
      path: "/login",
      name: "login",
      meta: {
        public: true,
        title: "Ingresar — SunatAuto · JyT Estudio Contable",
        robots: "noindex, nofollow",
      },
      component: () => import("../views/LoginView.vue"),
    },
    {
      path: "/app",
      name: "dashboard",
      meta: { title: "Resumen — SunatAuto", robots: "noindex, nofollow" },
      component: () => import("../views/DashboardView.vue"),
    },
    {
      path: "/app/comprobantes",
      name: "comprobantes",
      meta: { title: "Comprobantes SIRE — SunatAuto", robots: "noindex, nofollow" },
      component: () => import("../views/ComprobantesView.vue"),
    },
    {
      path: "/app/vouchers",
      name: "vouchers",
      meta: { title: "Vouchers — SunatAuto", robots: "noindex, nofollow" },
      component: () => import("../views/VouchersView.vue"),
    },
    {
      path: "/app/revision",
      name: "revision",
      meta: { title: "Revisión Manual — SunatAuto", robots: "noindex, nofollow" },
      component: () => import("../views/ReviewQueueView.vue"),
    },
    {
      path: "/app/conciliaciones",
      name: "conciliaciones",
      meta: { title: "Conciliaciones — SunatAuto", robots: "noindex, nofollow" },
      component: () => import("../views/AllocationsView.vue"),
    },
    {
      path: "/app/alertas",
      name: "alertas",
      meta: { title: "Alertas y Fallos — SunatAuto", robots: "noindex, nofollow" },
      component: () => import("../views/AlertsView.vue"),
    },
    {
      path: "/app/empresas",
      name: "empresas",
      meta: { title: "Empresas — SunatAuto", robots: "noindex, nofollow" },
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

router.afterEach((to) => {
  if (typeof to.meta.title === "string") {
    document.title = to.meta.title;
  }
  const robots = typeof to.meta.robots === "string" ? to.meta.robots : "noindex, nofollow";
  const metaRobots = document.querySelector('meta[name="robots"]');
  if (metaRobots) {
    metaRobots.setAttribute("content", robots);
  }
});

export default router;
