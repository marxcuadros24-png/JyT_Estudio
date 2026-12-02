import { expect, test } from "@playwright/test";

/**
 * Camino crítico E2E:
 *   1. Iniciar sesión
 *   2. Subir voucher (con aviso de empresa destino + IA externa)
 *   3. Ir a Revisión Manual y conciliar candidato
 *   4. Ir a Conciliaciones y anular (soft-cancel)
 *
 * Usa rutas interceptadas para ejecutarse determinísticamente sin depender de Gemini ni SUNAT.
 */
test("camino crítico: subir voucher -> revisión -> conciliar -> anular", async ({ page }) => {
  const company = {
    id: 1,
    ruc: "20131312955",
    razon_social: "JYT ESTUDIO CONTABLE S.A.C.",
    activo: true,
    creado_en: "2026-12-01T00:00:00Z",
    credenciales_configuradas: true,
    ultimo_sync_estado: "OK",
    ultimo_sync_fecha: "2026-12-01T06:00:00Z",
    errores_recientes: 0,
    rol_usuario: "ADMIN",
  };

  let reviewOpen = true;
  let allocationActive: boolean | null = true;

  await page.route("**/api/v1/auth/csrf/", (r) => r.fulfill({ json: { csrfToken: "e2e-csrf" } }));
  await page.route("**/api/v1/auth/me/", (r) =>
    r.fulfill({ json: { id: 1, username: "marx", email: "marx@jyt.pe", is_staff: true } })
  );
  await page.route("**/api/v1/companies/", (r) => r.fulfill({ json: [company] }));
  await page.route("**/api/v1/companies/1/dashboard/**", (r) =>
    r.fulfill({
      json: {
        company,
        kpis: {
          conciliaciones_activas: 0,
          conciliado_pen: "0.00",
          conciliado_usd: "0.00",
          pendientes_count: 1,
          pendiente_pen: "1000.00",
          pendiente_usd: "0.00",
          review_queue_abiertos: reviewOpen ? 1 : 0,
          vouchers_total: 1,
          ultimo_sync_sire: null,
        },
        recent_jobs: [],
      },
    })
  );
  await page.route("**/api/v1/companies/1/vouchers/?*", (r) =>
    r.fulfill({ json: { count: 0, page: 1, page_size: 50, results: [] } })
  );
  await page.route("**/api/v1/companies/1/vouchers/upload/", (r) =>
    r.fulfill({
      status: 202,
      json: {
        id: 7,
        nombre: "yape_demo.png",
        file_sha256: "a".repeat(64),
        mime_type: "image/png",
        tamano_bytes: 120,
        estado: "PENDIENTE",
        detalle_error: null,
        vouchers_count: 0,
        creado_en: "2026-12-01T15:00:00Z",
      },
    })
  );
  await page.route("**/api/v1/companies/1/vouchers/files/7/", (r) =>
    r.fulfill({
      json: {
        id: 7,
        nombre: "yape_demo.png",
        file_sha256: "a".repeat(64),
        mime_type: "image/png",
        tamano_bytes: 120,
        estado: "PROCESADO",
        detalle_error: null,
        vouchers_count: 1,
        creado_en: "2026-12-01T15:00:00Z",
      },
    })
  );
  await page.route("**/api/v1/companies/1/review-queue/**", (r) => {
    if (r.request().method() === "POST") {
      reviewOpen = false;
      return r.fulfill({ status: 201, json: { id: 99, activa: true } });
    }
    return r.fulfill({
      json: reviewOpen
        ? [
            {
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
                entidad: "YAPE",
                numero_operacion: "445566",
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
                  saldo_pendiente: "1000.00",
                  monto_sugerido: "1000.00",
                  score: "90.00",
                },
              ],
            },
          ]
        : [],
    });
  });
  await page.route("**/api/v1/companies/1/allocations/**", (r) => {
    if (r.request().url().includes("/cancel/")) {
      allocationActive = null;
      return r.fulfill({ json: { id: 99, activa: null } });
    }
    return r.fulfill({
      json: [
        {
          id: 99,
          comprobante_id: 100,
          comprobante_referencia: "F001-100",
          comprobante_contraparte: "CLIENTE ALFA S.A.C.",
          voucher_id: 55,
          voucher_entidad: "YAPE",
          voucher_operacion: "445566",
          voucher_fecha: "2026-11-28",
          moneda_comprobante: "PEN",
          moneda_voucher: "PEN",
          monto_aplicado: "1000.00",
          monto_voucher_aplicado: "1000.00",
          tipo_cambio_aplicado: null,
          score: "90.00",
          metodo: "MANUAL",
          observacion: "Aprobado",
          activa: allocationActive,
          creado_por_username: "marx",
          creado_en: "2026-12-01T15:05:00Z",
          anulada_at: null,
          anulada_por_username: null,
          motivo_anulacion: null,
        },
      ],
    });
  });

  // 1) Ir a Vouchers y subir archivo
  await page.goto("/app/vouchers");
  await expect(page.getByText("Google Gemini")).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles({
    name: "yape_demo.png",
    mimeType: "image/png",
    buffer: Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0]),
  });
  await expect(page.getByText(/procesado: 1 voucher/i)).toBeVisible({ timeout: 8000 });

  // 2) Ir a Revisión Manual y conciliar
  await page.getByRole("link", { name: "Revisión Manual" }).click();
  await expect(page.getByText("F001-100")).toBeVisible();
  await page.getByRole("button", { name: "Conciliar" }).click();
  await expect(page.getByText(/Cola de revisión al día/i)).toBeVisible();

  // 3) Ir a Conciliaciones y anular (soft-cancel)
  await page.getByRole("link", { name: "Conciliaciones" }).click();
  await page.getByRole("button", { name: "Anular" }).click();
  await page.getByPlaceholder(/Reclasificación/i).fill("Reversión E2E");
  await page.getByRole("button", { name: "Confirmar anulación" }).click();
  await expect(page.getByText("ANULADA")).toBeVisible();
});
