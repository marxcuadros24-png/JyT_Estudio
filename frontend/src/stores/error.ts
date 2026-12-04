import { readonly, ref } from "vue";

export interface GlobalAppError {
  message: string;
  info?: string;
}

const fatalError = ref<GlobalAppError | null>(null);

export function reportGlobalError(err: unknown, info?: string): void {
  const message =
    err instanceof Error && err.message
      ? err.message
      : "Ocurrió un error inesperado al renderizar la interfaz.";
  fatalError.value = { message, info };
}

export function clearGlobalError(): void {
  fatalError.value = null;
}

export function useGlobalError() {
  return {
    fatalError: readonly(fatalError),
    clearGlobalError,
  };
}
