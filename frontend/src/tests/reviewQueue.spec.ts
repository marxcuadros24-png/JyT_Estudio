import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import { flushPromises, mount } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";
import { useAppStore } from "../stores/app";
import { formatMoney } from "../utils/format";
import ReviewQueueView from "../views/ReviewQueueView.vue";

const sampleReview = {
  id: 10,
  entidad_tipo: "VOUCHER",
  entidad_id: 55,
  motivo: "Empate entre F001-100 y F001-101",
  resuelto: false,
  version: 1,
  resuelto_en: null,
  resuelto_por_username: null,
  creado_en: "2026-12-01T15:00:00Z",
  voucher: {
    id: 55,
    file_sha256: "a".repeat(64),
    direccion: "INGRESO",
    entidad: "BCP",
    numero_operacion: "112233",
    fecha_pago: "2026-11-28",
    moneda: "PEN",
    monto: "1000.00",
    saldo_disponible: "1000.00",
    titular_origen_destino: "CLIENTE ALFA SAC",
    cuenta_destino_masked: "****8099",
    validacion_ok: true,
    estado_conciliacion: "REVISION_MANUAL",
    creado_en: "2026-12-01T15:00:00Z",
  },
  candidatos_json: [
    {
      comprobante_id: 100,
      referencia: "F001-100",
      ruc_contraparte: "20509876543",
      razon_social: "CLIENTE ALFA S.A.C.",
      saldo_pendiente: "1000.00",
      monto_sugerido: "1000.00",
      score: "90.00",
      razones: ["RUC coincide", "Monto coincide"],
    },
  ],
};

const server = setupServer(
  http.get("*/api/v1/auth/csrf/", () => HttpResponse.json({ csrfToken: "test-csrf" })),
  http.get("*/api/v1/companies/1/review-queue/", () => HttpResponse.json([sampleReview]))
);

beforeAll(() => server.listen());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function mountReviewView() {
  const { state } = useAppStore();
  state.companies = [
    {
      id: 1,
      ruc: "20131312955",
      razon_social: "JYT ESTUDIO CONTABLE S.A.C.",
      activo: true,
      creado_en: "2026-12-01T00:00:00Z",
      credenciales_configuradas: true,
      ultimo_sync_estado: "OK",
      ultimo_sync_fecha: "2026-12-01T06:00:00Z",
      errores_recientes: 0,
      rol_usuario: "CONTADOR",
    },
  ];
  state.activeCompanyId = 1;

  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return mount(ReviewQueueView, {
    global: {
      plugins: [[VueQueryPlugin, { queryClient: qc }]],
    },
  });
}

describe("formatMoney (sin float)", () => {
  it("formatea strings decimales grandes sin perder precisión IEEE-754", () => {
    expect(formatMoney("123456789012345678.95", "PEN")).toBe("S/ 123,456,789,012,345,678.95");
    expect(formatMoney("-1180.5", "USD")).toBe("-US$ 1,180.50");
  });
});

describe("ReviewQueueView con MSW + TanStack Query", () => {
  it("carga casos pendientes y concilia reenviando version optimista", async () => {
    let capturedBody: Record<string, unknown> | null = null;
    server.use(
      http.post("*/api/v1/companies/1/review-queue/10/reconcile/", async ({ request }) => {
        capturedBody = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: 77, activa: true }, { status: 201 });
      })
    );

    const wrapper = mountReviewView();
    await flushPromises();
    await new Promise((r) => setTimeout(r, 20));
    await flushPromises();

    expect(wrapper.text()).toContain("F001-100");
    expect(wrapper.text()).toContain("BCP 112233");

    const reconcileBtn = wrapper.findAll("button").find((b) => b.text().includes("Conciliar"));
    expect(reconcileBtn).toBeDefined();
    await reconcileBtn!.trigger("click");
    await flushPromises();

    expect(capturedBody).toMatchObject({
      comprobante_id: 100,
      monto_aplicado: "1000.00",
      version: 1,
    });
    expect(wrapper.text()).toContain("Voucher conciliado con F001-100");
  });

  it("muestra conflicto 409 claro cuando otro contador ya resolvió el caso", async () => {
    server.use(
      http.post("*/api/v1/companies/1/review-queue/10/reconcile/", () =>
        HttpResponse.json(
          { detail: "Este caso ya fue resuelto por ana_contador (2026-12-01 20:10 UTC)." },
          { status: 409 }
        )
      )
    );

    const wrapper = mountReviewView();
    await flushPromises();
    await new Promise((r) => setTimeout(r, 20));
    await flushPromises();

    const reconcileBtn = wrapper.findAll("button").find((b) => b.text().includes("Conciliar"));
    await reconcileBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("ana_contador");
  });
});
