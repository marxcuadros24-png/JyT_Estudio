import { computed, reactive } from "vue";
import { api, ApiError } from "../api/client";
import type { Company, UserProfile } from "../types/api";

const STORAGE_KEY = "sunatauto_active_company_id";

interface AppState {
  user: UserProfile | null;
  authChecked: boolean;
  companies: Company[];
  activeCompanyId: number | null;
  periodo: string;
}

const savedId = Number(localStorage.getItem(STORAGE_KEY) || "0") || null;

const state = reactive<AppState>({
  user: null,
  authChecked: false,
  companies: [],
  activeCompanyId: savedId,
  periodo: "",
});

export function useAppStore() {
  const activeCompany = computed<Company | null>(
    () => state.companies.find((c) => c.id === state.activeCompanyId) ?? state.companies[0] ?? null
  );

  async function initSession(): Promise<void> {
    try {
      state.user = await api.me();
      await loadCompanies();
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        state.user = null;
      }
    } finally {
      state.authChecked = true;
    }
  }

  async function login(username: string, password: string): Promise<void> {
    state.user = await api.login(username, password);
    state.authChecked = true;
    await loadCompanies();
  }

  async function logout(): Promise<void> {
    try {
      await api.logout();
    } finally {
      state.user = null;
      state.companies = [];
      state.activeCompanyId = null;
      localStorage.removeItem(STORAGE_KEY);
    }
  }

  async function loadCompanies(): Promise<void> {
    state.companies = await api.listCompanies();
    if (state.companies.length === 0) {
      state.activeCompanyId = null;
      return;
    }
    const stillExists = state.companies.some((c) => c.id === state.activeCompanyId);
    if (!stillExists) {
      selectCompany(state.companies[0]!.id);
    }
  }

  function selectCompany(companyId: number): void {
    state.activeCompanyId = companyId;
    localStorage.setItem(STORAGE_KEY, String(companyId));
  }

  function setPeriodo(value: string): void {
    state.periodo = value;
  }

  return {
    state,
    activeCompany,
    initSession,
    login,
    logout,
    loadCompanies,
    selectCompany,
    setPeriodo,
  };
}
