export interface UserProfile {
  id: number;
  username: string;
  email: string;
  is_staff: boolean;
  is_superuser?: boolean;
}

export interface PaginatedResponse<T> {
  count: number;
  page: number;
  page_size: number;
  results: T[];
}

export interface Company {
  id: number;
  ruc: string;
  razon_social: string;
  activo: boolean;
  creado_en: string;
  credenciales_configuradas: boolean;
  ultimo_sync_estado: "RUNNING" | "OK" | "ADVERTENCIA" | "ERROR" | null;
  ultimo_sync_fecha: string | null;
  errores_recientes: number;
  rol_usuario: "ADMIN" | "CONTADOR" | "LECTURA" | null;
}

export interface CompanyCreatePayload {
  ruc: string;
  razon_social: string;
  client_id: string;
  client_secret: string;
  usuario_sol: string;
  clave_sol: string;
  activo?: boolean;
}

export interface JobRun {
  id: number;
  job_run_id?: number;
  job_name: string;
  estado: "RUNNING" | "OK" | "ADVERTENCIA" | "ERROR";
  registros_procesados: number;
  detalle: string | null;
  alerta_enviada: boolean;
  iniciado_en: string;
  finalizado_en: string | null;
}

export interface DashboardData {
  company: Company;
  kpis: {
    conciliaciones_activas: number;
    conciliado_pen: string;
    conciliado_usd: string;
    pendientes_count: number;
    pendiente_pen: string;
    pendiente_usd: string;
    review_queue_abiertos: number;
    vouchers_total: number;
    ultimo_sync_sire: JobRun | null;
  };
  recent_jobs: JobRun[];
}

export interface Comprobante {
  id: number;
  registro: "COMPRA" | "VENTA";
  periodo: string;
  tipo_comprobante: string;
  serie: string;
  numero: string;
  referencia: string;
  fecha_emision: string;
  fecha_vencimiento: string | null;
  ruc_contraparte: string;
  razon_social_contraparte: string | null;
  moneda: "PEN" | "USD";
  tipo_cambio: string | null;
  base_imponible: string;
  igv: string;
  importe_total: string;
  monto_detraccion: string;
  monto_retencion: string;
  monto_percepcion: string;
  doc_modificado_tipo: string | null;
  doc_modificado_serie: string | null;
  doc_modificado_numero: string | null;
  estado_sunat: "VIGENTE" | "ANULADO" | "RECTIFICADO";
  estado_pago: "PENDIENTE" | "PARCIAL" | "CONCILIADO" | "ANULADO";
  notas_credito: string;
  importe_exigible: string;
  total_pagado: string;
  saldo_pendiente: string;
}

export interface Voucher {
  id: number;
  file_sha256: string;
  direccion: "EGRESO" | "INGRESO" | null;
  entidad: string;
  numero_operacion: string | null;
  fecha_pago: string;
  moneda: "PEN" | "USD";
  monto: string;
  saldo_disponible: string;
  titular_origen_destino: string | null;
  cuenta_destino_masked: string | null;
  validacion_ok: boolean;
  estado_conciliacion: "PENDIENTE" | "PARCIAL" | "CONCILIADO" | "REVISION_MANUAL";
  creado_en: string;
}

export interface VoucherFileStatus {
  id: number;
  nombre: string;
  file_sha256: string;
  mime_type: string;
  tamano_bytes: number;
  estado: "PENDIENTE" | "PROCESADO" | "RECHAZADO";
  detalle_error: string | null;
  vouchers_count: number;
  creado_en: string;
}

export interface ReviewCandidate {
  comprobante_id: number;
  referencia: string;
  ruc_contraparte?: string;
  razon_social?: string;
  fecha_emision?: string;
  saldo_pendiente: string;
  monto_sugerido: string;
  score: string;
  amount_match?: string;
  razones?: string[];
}

export interface ReviewQueueItem {
  id: number;
  entidad_tipo: "VOUCHER" | "COMPROBANTE";
  entidad_id: number;
  motivo: string;
  candidatos_json: ReviewCandidate[] | null;
  resuelto: boolean;
  version: number;
  resuelto_en: string | null;
  resuelto_por_username: string | null;
  creado_en: string;
  voucher: Voucher | null;
}

export interface PaymentAllocation {
  id: number;
  comprobante_id: number;
  comprobante_referencia: string;
  comprobante_contraparte: string | null;
  voucher_id: number;
  voucher_entidad: string;
  voucher_operacion: string | null;
  voucher_fecha: string;
  moneda_comprobante: "PEN" | "USD";
  moneda_voucher: "PEN" | "USD";
  monto_aplicado: string;
  monto_voucher_aplicado: string;
  tipo_cambio_aplicado: string | null;
  score: string | null;
  metodo: "AUTOMATICO" | "MANUAL";
  observacion: string | null;
  activa: boolean | null;
  creado_por_username: string | null;
  creado_en: string;
  anulada_at: string | null;
  anulada_por_username: string | null;
  motivo_anulacion: string | null;
}

export interface AlertsData {
  failed_jobs: JobRun[];
  rejected_files: VoucherFileStatus[];
}
