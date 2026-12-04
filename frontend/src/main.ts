import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import { createApp } from "vue";
import App from "./App.vue";
import router from "./router";
import { reportGlobalError } from "./stores/error";
import "./style.css";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60_000,
      gcTime: 30 * 60_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const app = createApp(App);

app.config.errorHandler = (err, _instance, info) => {
  if (import.meta.env.DEV) {
    console.error("[SunatAuto Error]", info, err);
  }
  reportGlobalError(err, info);
};

app.use(router).use(VueQueryPlugin, { queryClient }).mount("#app");
