<!--
  design-taste-frontend · kind: service (site-kind: other)
  deal: hero=photo | palette=cool-white-slate | type=host | moment=pinned-chapters
        nav=nav-mega | footer=footer-dark | close=close-type | rhythm=surface-pairs | buttons=solid | mark=wordmark
-->
<script setup lang="ts">
import { ArrowRight, BookOpen, ChevronDown, Menu, X } from "lucide-vue-next";
import { computed, onMounted, onUnmounted, reactive, ref } from "vue";
import { useAppStore } from "../stores/app";

const { state } = useAppStore();
const isAuthenticated = computed(() => Boolean(state.user));

const mobileMenuOpen = ref(false);
const servicesMenuOpen = ref(false);
const activeChapter = ref(0);
const chaptersRef = ref<HTMLElement | null>(null);

const services = [
  {
    code: "01",
    title: "Registros SIRE y libros electrónicos",
    detail:
      "Descarga y validación mensual del Registro de Compras (RCE) y Ventas (RVIE) directo desde SUNAT, descontando Notas de Crédito y detracciones.",
    meta: "Régimen MYPE y General",
  },
  {
    code: "02",
    title: "Declaraciones tributarias mensuales",
    detail:
      "Cálculo de IGV, renta mensual, PDT/PLAME y calendario de vencimientos por último dígito de RUC con revisión previa al cierre.",
    meta: "Calendario SUNAT",
  },
  {
    code: "03",
    title: "Conciliación bancaria por comprobante",
    detail:
      "Cruce auditable entre comprobantes electrónicos y constancias de BCP, BBVA, Interbank, Scotiabank, Yape y Plin en soles y dólares.",
    meta: "6 entidades bancarias",
  },
  {
    code: "04",
    title: "Estados financieros y planillas",
    detail:
      "Balances mensuales, flujo de caja, cálculo de planillas y reportes Excel listos para gerencia, bancos y auditoría externa.",
    meta: "Cierre mensual auditable",
  },
];

const chapters = [
  {
    step: "01",
    title: "Diagnóstico tributario inicial",
    body: "Revisamos tus declaraciones previas, propuestas SIRE y cuentas bancarias para ordenar el calendario mensual sin contingencias.",
    image: "/images/advisory-meeting.webp",
    alt: "Contador senior de JyT revisando estados financieros junto a una empresaria en oficina",
    mode: "photo" as const,
  },
  {
    step: "02",
    title: "Sincronización con SunatAuto",
    body: "Conectamos tus credenciales SOL cifradas para descargar RCE y RVIE y leer constancias bancarias con validación determinística.",
    image: "/images/sire-sync.webp",
    alt: "Estación de trabajo contable con reportes financieros y libros ordenados",
    mode: "ui" as const,
  },
  {
    step: "03",
    title: "Cierre mensual y reporte gerencial",
    body: "Cada cruce queda trazado en tu panel web. Apruebas casos en revisión y exportas el libro conciliado en Excel en cualquier momento.",
    image: "/images/hero-office.webp",
    alt: "Escritorio financiero con reportes listos para cierre mensual",
    mode: "photo" as const,
  },
];

const previewMatches = [
  {
    ref: "F001-001284",
    counterparty: "Inversiones Pacífico S.A.C.",
    bank: "BCP · Op. 00482911",
    amount: "S/ 4,720.00",
    score: "96.5",
    status: "Conciliado",
  },
  {
    ref: "F001-001290",
    counterparty: "Distribuidora Andina S.R.L.",
    bank: "BBVA · Op. 901244A",
    amount: "S/ 1,850.00",
    score: "92.0",
    status: "Conciliado",
  },
  {
    ref: "E001-000412",
    counterparty: "Servicios Logísticos Lima S.A.C.",
    bank: "Yape · Op. 782341",
    amount: "S/ 640.00",
    score: "78.0",
    status: "En revisión",
  },
];

const contact = reactive({
  nombre: "",
  correo: "",
  empresa: "",
  mensaje: "",
});
const formErrors = reactive({
  nombre: "",
  correo: "",
  empresa: "",
  mensaje: "",
});
const contactSent = ref(false);

function validateAndSubmit(): void {
  formErrors.nombre = contact.nombre.trim() ? "" : "Escribe tu nombre completo.";
  formErrors.correo =
    contact.correo.includes("@") && contact.correo.includes(".")
      ? ""
      : "Escribe un correo corporativo válido.";
  formErrors.empresa = contact.empresa.trim() ? "" : "Escribe la razón social de tu empresa.";
  formErrors.mensaje =
    contact.mensaje.trim().length >= 10
      ? ""
      : "Cuéntanos brevemente qué necesitas (mínimo 10 caracteres).";

  if (formErrors.nombre || formErrors.correo || formErrors.empresa || formErrors.mensaje) {
    return;
  }

  contactSent.value = true;
  contact.nombre = "";
  contact.correo = "";
  contact.empresa = "";
  contact.mensaje = "";
}

let scrollRafId: number | null = null;

function updateActiveChapter(): void {
  scrollRafId = null;
  const el = chaptersRef.value;
  if (!el || window.innerWidth < 1024) return;
  const rect = el.getBoundingClientRect();
  const totalScrollable = Math.max(1, el.offsetHeight - window.innerHeight);
  const progress = Math.min(1, Math.max(0, -rect.top / totalScrollable));
  const idx = Math.min(chapters.length - 1, Math.floor(progress * chapters.length));
  if (activeChapter.value !== idx) {
    activeChapter.value = idx;
  }
}

function onScrollChapters(): void {
  if (scrollRafId !== null) return;
  scrollRafId = window.requestAnimationFrame(updateActiveChapter);
}

onMounted(() => {
  window.addEventListener("scroll", onScrollChapters, { passive: true });
});

onUnmounted(() => {
  window.removeEventListener("scroll", onScrollChapters);
  if (scrollRafId !== null) {
    window.cancelAnimationFrame(scrollRafId);
    scrollRafId = null;
  }
});
</script>

<template>
  <div class="jyt-site">
    <!-- Fixed opaque header (nav-mega) -->
    <header class="jyt-nav">
      <div class="jyt-wrap jyt-nav__bar">
        <a class="jyt-skip" href="#top">Saltar al contenido</a>

        <a href="#top" class="jyt-brand">
          <img
            src="/logo-jyt.webp"
            alt="JyT Estudio Contable"
            width="36"
            height="36"
            decoding="async"
            class="jyt-brand__img"
          />
          <span class="jyt-brand__name">JyT Estudio Contable</span>
        </a>

        <nav class="jyt-nav__links" aria-label="Navegación principal">
          <div
            class="jyt-nav__item"
            @mouseenter="servicesMenuOpen = true"
            @mouseleave="servicesMenuOpen = false"
          >
            <a href="#servicios" class="jyt-nav__link">
              Servicios
              <ChevronDown class="h-3.5 w-3.5" :stroke-width="1.75" />
            </a>
            <div v-if="servicesMenuOpen" class="jyt-mega">
              <div class="jyt-wrap jyt-mega__grid">
                <div class="jyt-mega__col">
                  <p class="jyt-label">Contabilidad y tributación</p>
                  <a href="#servicios" @click="servicesMenuOpen = false">
                    Registros SIRE (RCE y RVIE)
                    <span>Sincronización mensual directa con SUNAT</span>
                  </a>
                  <a href="#servicios" @click="servicesMenuOpen = false">
                    Declaraciones PDT y PLAME
                    <span>Control preventivo de IGV, renta y vencimientos</span>
                  </a>
                </div>
                <div class="jyt-mega__col">
                  <p class="jyt-label">Control financiero</p>
                  <a href="#sire" @click="servicesMenuOpen = false">
                    Conciliación bancaria SunatAuto
                    <span>BCP, BBVA, Interbank, Scotiabank, Yape y Plin</span>
                  </a>
                  <a href="#proceso" @click="servicesMenuOpen = false">
                    Estados financieros y planillas
                    <span>Reportes auditables y exportación Excel</span>
                  </a>
                </div>
                <div class="jyt-mega__photo">
                  <img
                    src="/images/advisory-meeting.webp"
                    alt="Sesión de asesoría contable en JyT Estudio Contable"
                    width="480"
                    height="320"
                    loading="lazy"
                    decoding="async"
                  />
                </div>
              </div>
            </div>
          </div>

          <a href="#sire" class="jyt-nav__link">SIRE</a>
          <a href="#proceso" class="jyt-nav__link">Proceso</a>
          <a href="#diagnostico" class="jyt-nav__link">Contacto</a>
        </nav>

        <div class="jyt-nav__actions">
          <RouterLink :to="isAuthenticated ? '/app' : '/login'" class="jyt-nav__secondary">
            {{ isAuthenticated ? "Panel" : "Ingresar" }}
          </RouterLink>
          <a href="#diagnostico" class="jyt-btn jyt-btn--primary">
            Solicitar diagnóstico
          </a>
        </div>

        <button
          type="button"
          class="jyt-nav__toggle"
          :aria-expanded="mobileMenuOpen"
          aria-label="Abrir menú"
          @click="mobileMenuOpen = !mobileMenuOpen"
        >
          <X v-if="mobileMenuOpen" class="h-5 w-5" :stroke-width="1.75" />
          <Menu v-else class="h-5 w-5" :stroke-width="1.75" />
        </button>
      </div>

      <!-- Menú móvil -->
      <nav v-if="mobileMenuOpen" aria-label="Navegación móvil" class="jyt-mobile-menu">
        <div class="jyt-wrap flex flex-col gap-1 py-4">
          <a href="#servicios" class="jyt-mobile-link" @click="mobileMenuOpen = false">Servicios</a>
          <a href="#sire" class="jyt-mobile-link" @click="mobileMenuOpen = false">SIRE</a>
          <a href="#proceso" class="jyt-mobile-link" @click="mobileMenuOpen = false">Proceso</a>
          <a href="#diagnostico" class="jyt-mobile-link" @click="mobileMenuOpen = false">Contacto</a>
          <RouterLink
            :to="isAuthenticated ? '/app' : '/login'"
            class="jyt-mobile-link"
            @click="mobileMenuOpen = false"
          >
            {{ isAuthenticated ? "Ir al panel contable" : "Ingresar al panel" }}
          </RouterLink>
          <a
            href="#diagnostico"
            class="jyt-btn jyt-btn--primary mt-3 w-full justify-center"
            @click="mobileMenuOpen = false"
          >
            Solicitar diagnóstico
          </a>
        </div>
      </nav>
    </header>

    <main id="top">
      <!-- Pantalla 1: Hero photo (full-bleed photograph, solid box on calm left side, no scrim) -->
      <section class="jyt-hero" aria-labelledby="hero-h">
        <img
          src="/images/hero-office.webp"
          alt="Escritorio ejecutivo de JyT Estudio Contable con reportes financieros ordenados"
          width="1920"
          height="1080"
          fetchpriority="high"
          decoding="async"
          class="jyt-hero__bg"
        />
        <div class="jyt-wrap jyt-hero__wrap">
          <div class="jyt-hero__box jyt-enter">
            <h1 id="hero-h" class="jyt-h1">Estudio contable para empresas en Lima</h1>
            <p class="jyt-hero__lead">
              Registros SIRE (RCE y RVIE), declaraciones mensuales ante SUNAT y conciliación
              bancaria en 6 entidades peruanas en soles y dólares.
            </p>
            <div class="jyt-btn-row">
              <a href="#diagnostico" class="jyt-btn jyt-btn--primary">
                Solicitar diagnóstico
                <ArrowRight class="jyt-arrow h-4 w-4" :stroke-width="1.75" />
              </a>
              <RouterLink
                :to="isAuthenticated ? '/app' : '/login'"
                class="jyt-btn jyt-btn--secondary"
              >
                Ingresar al panel
              </RouterLink>
            </div>
          </div>
        </div>
      </section>

      <!-- Pantalla 2: Servicios (surface-pairs: --p-bg) -->
      <section id="servicios" class="jyt-section jyt-ground-main" aria-labelledby="servicios-h">
        <div class="jyt-wrap">
          <div class="jyt-section-head">
            <h2 id="servicios-h" class="jyt-h2">
              Contabilidad y control tributario.
              <span class="jyt-muted">Atención a MYPEs y empresas en Régimen General.</span>
            </h2>
          </div>

          <div class="jyt-services-grid">
            <article v-for="s in services" :key="s.code" class="jyt-card">
              <div class="jyt-card__top">
                <span class="font-mono-data jyt-card__code">{{ s.code }}</span>
                <span class="jyt-card__meta">{{ s.meta }}</span>
              </div>
              <h3 class="jyt-h3">{{ s.title }}</h3>
              <p class="jyt-body">{{ s.detail }}</p>
            </article>
          </div>
        </div>
      </section>

      <!-- Pantalla 3: Plataforma SunatAuto (surface-pairs: --p-surface) -->
      <section id="sire" class="jyt-section jyt-ground-surface" aria-labelledby="sire-h">
        <div class="jyt-wrap jyt-split">
          <div class="jyt-split__text">
            <div class="jyt-section-head">
              <h2 id="sire-h" class="jyt-h2">
                Plataforma SunatAuto.
                <span class="jyt-muted">Cada comprobante SIRE cruzado con su pago real.</span>
              </h2>
              <p class="jyt-lead-sm">
                Cada cliente de JyT accede a su consola aislada con credenciales SOL cifradas,
                cálculo de saldos en servidor y exportación directa a Excel.
              </p>
            </div>

            <ul class="jyt-rows">
              <li>
                <span class="jyt-rows__name">Descuento de Notas de Crédito (07)</span>
                <span class="font-mono-data jyt-rows__val">Automático</span>
              </li>
              <li>
                <span class="jyt-rows__name">Detracciones y retenciones</span>
                <span class="font-mono-data jyt-rows__val">Saldo real</span>
              </li>
              <li>
                <span class="jyt-rows__name">Revisión manual con control de versión</span>
                <span class="font-mono-data jyt-rows__val">Auditable</span>
              </li>
            </ul>

            <div class="mt-8">
              <RouterLink
                :to="isAuthenticated ? '/app' : '/login'"
                class="jyt-btn jyt-btn--secondary"
              >
                Abrir consola SunatAuto
                <ArrowRight class="jyt-arrow h-4 w-4" :stroke-width="1.75" />
              </RouterLink>
            </div>
          </div>

          <div class="jyt-app-frame">
            <div class="jyt-app-frame__bar">
              <span class="jyt-app-frame__title">SunatAuto · Conciliación SIRE</span>
              <span class="font-mono-data jyt-app-frame__period">Periodo 202611</span>
            </div>

            <div class="divide-y divide-[var(--p-line)]">
              <div v-for="row in previewMatches" :key="row.ref" class="jyt-app-row">
                <div class="min-w-0">
                  <div class="flex items-center gap-2">
                    <span class="font-mono-data text-sm font-medium text-[var(--p-ink)]">
                      {{ row.ref }}
                    </span>
                    <span class="truncate text-sm text-[var(--p-muted)]">{{ row.counterparty }}</span>
                  </div>
                  <p class="font-mono-data mt-1 text-[13px] text-[var(--p-muted)]">
                    {{ row.bank }} · Score {{ row.score }}
                  </p>
                </div>

                <div class="flex shrink-0 items-center gap-3">
                  <span class="tabular-nums text-base font-medium text-[var(--p-ink)]">
                    {{ row.amount }}
                  </span>
                  <span
                    class="jyt-pill"
                    :class="row.status === 'Conciliado' ? 'jyt-pill--ok' : 'jyt-pill--warn'"
                  >
                    {{ row.status }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Pantalla 4: Dealt Moment — pinned-chapters (2 screens tall on desktop) -->
      <section
        id="proceso"
        ref="chaptersRef"
        class="jyt-chapters jyt-ground-main"
        aria-labelledby="proceso-h"
      >
        <div class="jyt-chapters__sticky">
          <div class="jyt-wrap jyt-chapters__grid">
            <div class="min-w-0">
              <h2 id="proceso-h" class="jyt-h2">Cómo trabajamos cada mes</h2>

              <ol class="jyt-steps">
                <li
                  v-for="(ch, index) in chapters"
                  :key="ch.step"
                  class="jyt-step"
                  :class="{ 'is-active': activeChapter === index }"
                >
                  <button
                    type="button"
                    class="jyt-step__btn"
                    :aria-current="activeChapter === index ? 'step' : undefined"
                    @click="activeChapter = index"
                  >
                    <span class="font-mono-data jyt-step__num">{{ ch.step }}</span>
                    <span class="min-w-0 text-left">
                      <span class="jyt-step__title">{{ ch.title }}</span>
                      <span class="jyt-step__body">{{ ch.body }}</span>
                    </span>
                  </button>
                </li>
              </ol>
            </div>

            <div class="jyt-chapters__frame">
              <img
                v-for="(ch, index) in chapters"
                :key="ch.step"
                :src="ch.image"
                :alt="ch.alt"
                width="960"
                height="720"
                loading="lazy"
                decoding="async"
                class="jyt-chapters__img"
                :class="{ 'is-visible': activeChapter === index }"
              />
            </div>
          </div>
        </div>
      </section>

      <!-- Pantalla 5: Formulario de diagnóstico (surface-pairs: --p-surface) -->
      <section id="diagnostico" class="jyt-section jyt-ground-surface" aria-labelledby="diag-h">
        <div class="jyt-wrap jyt-split">
          <div class="jyt-split__text">
            <h2 id="diag-h" class="jyt-h2">
              Diagnóstico tributario.
              <span class="jyt-muted">Respondemos el mismo día hábil desde San Isidro, Lima.</span>
            </h2>
            <p class="jyt-lead-sm">
              Indícanos tu razón social y el volumen aproximado de comprobantes mensuales. Un
              contador colegiado de JyT revisará tu caso.
            </p>
            <dl class="jyt-contact-facts">
              <div>
                <dt>Ubicación</dt>
                <dd>San Isidro, Lima · Atención presencial y remota</dd>
              </div>
              <div>
                <dt>Correo</dt>
                <dd>
                  <a href="mailto:contacto@jyt-contable.example" class="jyt-inline-link">
                    contacto@jyt-contable.example
                  </a>
                </dd>
              </div>
            </dl>
          </div>

          <div class="min-w-0">
            <div v-if="contactSent" class="jyt-form-card" role="status">
              <h3 class="jyt-h3">Solicitud de diagnóstico registrada</h3>
              <p class="jyt-body mt-2">
                Recibimos tu consulta para JyT Estudio Contable. Responderemos a tu correo
                corporativo dentro del día hábil.
              </p>
              <button
                type="button"
                class="jyt-btn jyt-btn--secondary mt-6"
                @click="contactSent = false"
              >
                Enviar otra consulta
              </button>
            </div>

            <form v-else class="jyt-form-card" novalidate @submit.prevent="validateAndSubmit">
              <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label for="f-nombre" class="jyt-field-label">Nombre completo</label>
                  <input
                    id="f-nombre"
                    v-model="contact.nombre"
                    type="text"
                    autocomplete="name"
                    required
                    class="jyt-input"
                  />
                  <p v-if="formErrors.nombre" class="jyt-field-error">{{ formErrors.nombre }}</p>
                </div>

                <div>
                  <label for="f-correo" class="jyt-field-label">Correo corporativo</label>
                  <input
                    id="f-correo"
                    v-model="contact.correo"
                    type="email"
                    autocomplete="email"
                    required
                    class="jyt-input"
                  />
                  <p v-if="formErrors.correo" class="jyt-field-error">{{ formErrors.correo }}</p>
                </div>
              </div>

              <div>
                <label for="f-empresa" class="jyt-field-label">Razón social</label>
                <input
                  id="f-empresa"
                  v-model="contact.empresa"
                  type="text"
                  autocomplete="organization"
                  required
                  class="jyt-input"
                />
                <p v-if="formErrors.empresa" class="jyt-field-error">{{ formErrors.empresa }}</p>
              </div>

              <div>
                <label for="f-mensaje" class="jyt-field-label">Detalle de la consulta</label>
                <textarea
                  id="f-mensaje"
                  v-model="contact.mensaje"
                  rows="3"
                  required
                  class="jyt-input"
                />
                <p v-if="formErrors.mensaje" class="jyt-field-error">{{ formErrors.mensaje }}</p>
              </div>

              <button type="submit" class="jyt-btn jyt-btn--primary w-full sm:w-auto">
                Solicitar diagnóstico
                <ArrowRight class="jyt-arrow h-4 w-4" :stroke-width="1.75" />
              </button>
            </form>
          </div>
        </div>
      </section>
    </main>

    <!-- Footer compacto y completo -->
    <footer class="jyt-closing" aria-labelledby="close-h">
      <div class="jyt-wrap jyt-closing__wrap">
        <div class="jyt-close-type">
          <div>
            <h2 id="close-h" class="jyt-close-type__h">Ordena tu cierre contable este mes</h2>
            <p class="mt-2 text-sm text-[var(--p-inv-muted)]">
              Atención para MYPEs y empresas en Régimen General en Lima y provincias.
            </p>
          </div>
          <a href="#diagnostico" class="jyt-btn jyt-btn--inv">
            Solicitar diagnóstico
            <ArrowRight class="jyt-arrow h-4 w-4" :stroke-width="1.75" />
          </a>
        </div>

        <div class="jyt-footer-cols">
          <div class="jyt-footer-brand">
            <a href="#top" class="jyt-brand jyt-brand--inv">
              <img
                src="/logo-jyt.webp"
                alt="JyT Estudio Contable"
                width="36"
                height="36"
                loading="lazy"
                decoding="async"
                class="jyt-brand__img"
              />
              <span class="jyt-brand__name">JyT Estudio Contable</span>
            </a>
            <p class="jyt-footer-lede">
              Contabilidad tributaria, registros SUNAT SIRE y conciliación bancaria en San Isidro,
              Lima.
            </p>

            <!-- Redes sociales -->
            <div class="jyt-socials" aria-label="Redes sociales">
              <a
                href="https://www.linkedin.com"
                target="_blank"
                rel="noopener noreferrer"
                aria-label="LinkedIn de JyT Estudio Contable"
                class="jyt-social-btn"
              >
                <svg viewBox="0 0 24 24" class="h-4 w-4 fill-current" aria-hidden="true">
                  <path
                    d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z"
                  />
                </svg>
              </a>
              <a
                href="https://www.facebook.com"
                target="_blank"
                rel="noopener noreferrer"
                aria-label="Facebook de JyT Estudio Contable"
                class="jyt-social-btn"
              >
                <svg viewBox="0 0 24 24" class="h-4 w-4 fill-current" aria-hidden="true">
                  <path
                    d="M14 13.5h2.5l1-4H14v-2c0-1.03 0-2 2-2h1.5V2.14c-.326-.043-1.557-.14-2.857-.14C11.928 2 10 3.657 10 6.7v2.8H7v4h3V22h4v-8.5z"
                  />
                </svg>
              </a>
              <a
                href="https://www.instagram.com"
                target="_blank"
                rel="noopener noreferrer"
                aria-label="Instagram de JyT Estudio Contable"
                class="jyt-social-btn"
              >
                <svg viewBox="0 0 24 24" class="h-4 w-4 fill-current" aria-hidden="true">
                  <path
                    d="M7.8 2h8.4C19.4 2 22 4.6 22 7.8v8.4a5.8 5.8 0 0 1-5.8 5.8H7.8C4.6 22 2 19.4 2 16.2V7.8A5.8 5.8 0 0 1 7.8 2m-.2 2A3.6 3.6 0 0 0 4 7.6v8.8C4 18.39 5.61 20 7.6 20h8.8a3.6 3.6 0 0 0 3.6-3.6V7.6C20 5.61 18.39 4 16.4 4H7.6m9.65 1.5a1.25 1.25 0 0 1 1.25 1.25A1.25 1.25 0 0 1 17.25 8 1.25 1.25 0 0 1 16 6.75a1.25 1.25 0 0 1 1.25-1.25M12 7a5 5 0 0 1 5 5 5 5 0 0 1-5 5 5 5 0 0 1-5-5 5 5 0 0 1 5-5m0 2a3 3 0 0 0-3 3 3 3 0 0 0 3 3 3 3 0 0 0 3-3 3 3 0 0 0-3-3z"
                  />
                </svg>
              </a>
            </div>
          </div>

          <div class="jyt-footer-col">
            <h3>Estudio</h3>
            <ul>
              <li><a href="#servicios">Servicios</a></li>
              <li><a href="#sire">Plataforma SunatAuto</a></li>
              <li><a href="#proceso">Cómo trabajamos</a></li>
              <li><a href="#diagnostico">Diagnóstico tributario</a></li>
            </ul>
          </div>

          <div class="jyt-footer-col">
            <h3>Acceso y legal</h3>
            <ul>
              <li>
                <RouterLink :to="isAuthenticated ? '/app' : '/login'">
                  {{ isAuthenticated ? "Ir al panel contable" : "Ingresar al panel" }}
                </RouterLink>
              </li>
              <li><a href="#diagnostico">Política de privacidad</a></li>
              <li><a href="#diagnostico">Términos y condiciones</a></li>
              <li>
                <a href="#diagnostico" class="jyt-reclamaciones">
                  <BookOpen class="h-4 w-4 shrink-0" :stroke-width="1.75" />
                  Libro de Reclamaciones
                </a>
              </li>
            </ul>
          </div>

          <div class="jyt-footer-col">
            <h3>Medios de pago</h3>
            <p class="mb-2.5 text-xs leading-relaxed text-[var(--p-inv-muted)]">
              Transferencias interbancarias, depósitos y billeteras digitales:
            </p>
            <div class="jyt-payments" aria-label="Métodos de pago aceptados">
              <span class="jyt-pay-badge">BCP</span>
              <span class="jyt-pay-badge">BBVA</span>
              <span class="jyt-pay-badge">Interbank</span>
              <span class="jyt-pay-badge">Scotiabank</span>
              <span class="jyt-pay-badge">Yape</span>
              <span class="jyt-pay-badge">Plin</span>
            </div>
            <p class="mt-3 text-xs text-[var(--p-inv-muted)]">
              <a href="mailto:contacto@jyt-contable.example" class="hover:underline">
                contacto@jyt-contable.example
              </a>
            </p>
          </div>
        </div>

        <div class="jyt-footer-legal">
          <span>© 2026 JyT Estudio Contable. Todos los derechos reservados.</span>
          <span>San Isidro, Lima · Perú</span>
        </div>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.jyt-site {
  --p-bg: #f7f9fa;
  --p-surface: #ecf0f2;
  --p-ink: #1f3038;
  --p-muted: #5d6b72;
  --p-line: rgba(31, 48, 56, 0.13);
  --p-accent: #0d7480;
  --p-accent-hover: #095b65;
  --p-accent-ink: #ffffff;
  --p-inv-bg: #1f3038;
  --p-inv-surface: #2c3c44;
  --p-inv-ink: #f7f9fa;
  --p-inv-muted: #a6b2b8;
  --p-inv-line: rgba(247, 249, 250, 0.14);
  --r-lg: 14px;
  --r-md: 10px;
  --r-btn: 8px;
  --nav-h: 72px;
  --font-display: "Newsreader", Georgia, serif;
  --font-sans: "Plus Jakarta Sans", system-ui, sans-serif;

  font-family: var(--font-sans);
  background-color: var(--p-bg);
  color: var(--p-ink);
  min-height: 100svh;
}

.jyt-wrap {
  width: 100%;
  max-width: 1280px;
  margin-inline: auto;
  padding-inline: 24px;
}

@media (min-width: 1024px) {
  .jyt-wrap {
    padding-inline: 64px;
  }
}

/* Skip link */
.jyt-skip {
  position: absolute;
  left: -9999px;
  top: 12px;
  z-index: 60;
  background: var(--p-ink);
  color: var(--p-inv-ink);
  padding: 10px 16px;
  border-radius: var(--r-btn);
  font-size: 14px;
  font-weight: 500;
}

.jyt-skip:focus {
  left: 24px;
}

/* Fixed opaque header */
.jyt-nav {
  position: fixed;
  inset: 0 0 auto 0;
  z-index: 40;
  background-color: var(--p-bg);
  border-bottom: 1px solid var(--p-line);
}

.jyt-nav__bar {
  height: var(--nav-h);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
}

.jyt-brand {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
  color: var(--p-ink);
  text-decoration: none;
}

.jyt-brand--inv {
  color: var(--p-inv-ink);
}

.jyt-brand__img {
  width: 36px;
  height: 36px;
  border-radius: 6px;
  border: 1px solid var(--p-line);
  background: #ffffff;
  object-fit: contain;
}

.jyt-brand__name {
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 500;
  letter-spacing: -0.015em;
}

.jyt-nav__links {
  display: none;
  align-items: center;
  gap: 28px;
}

@media (min-width: 900px) {
  .jyt-nav__links {
    display: flex;
  }
}

.jyt-nav__item {
  position: relative;
}

.jyt-nav__link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  font-size: 15px;
  font-weight: 500;
  color: var(--p-ink);
  text-decoration: none;
  position: relative;
}

.jyt-nav__link::after {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: 10px;
  height: 1.5px;
  background: var(--p-accent);
  transform: scaleX(0);
  transform-origin: left;
  transition: transform 180ms ease-out;
}

.jyt-mega {
  position: fixed;
  left: 0;
  right: 0;
  top: var(--nav-h);
  background: var(--p-bg);
  border-bottom: 1px solid var(--p-line);
  padding-block: 32px;
}

.jyt-mega__grid {
  display: grid;
  grid-template-columns: 1fr 1fr 320px;
  gap: 32px;
  align-items: start;
}

.jyt-label {
  font-size: 13px;
  font-weight: 500;
  color: var(--p-muted);
  margin-bottom: 12px;
}

.jyt-mega__col {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.jyt-mega__col a {
  display: flex;
  flex-direction: column;
  padding: 10px 12px;
  border-radius: var(--r-btn);
  font-size: 15px;
  font-weight: 500;
  color: var(--p-ink);
  text-decoration: none;
}

.jyt-mega__col a span {
  font-size: 13px;
  font-weight: 400;
  color: var(--p-muted);
  margin-top: 2px;
}

.jyt-mega__photo {
  border-radius: var(--r-md);
  overflow: hidden;
  aspect-ratio: 3 / 2;
}

.jyt-mega__photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.jyt-nav__actions {
  display: none;
  align-items: center;
  gap: 16px;
}

@media (min-width: 900px) {
  .jyt-nav__actions {
    display: flex;
  }
}

.jyt-nav__secondary {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  padding-inline: 8px;
  font-size: 15px;
  font-weight: 500;
  color: var(--p-ink);
  text-decoration: none;
}

.jyt-nav__toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: var(--r-btn);
  border: 1px solid var(--p-line);
  background: var(--p-bg);
  color: var(--p-ink);
}

@media (min-width: 900px) {
  .jyt-nav__toggle {
    display: none;
  }
}

.jyt-mobile-menu {
  background: var(--p-bg);
  border-top: 1px solid var(--p-line);
}

.jyt-mobile-link {
  display: flex;
  align-items: center;
  min-height: 48px;
  font-size: 16px;
  font-weight: 500;
  color: var(--p-ink);
  text-decoration: none;
}

/* Buttons (solid system) */
.jyt-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 44px;
  padding: 0 24px;
  border-radius: var(--r-btn);
  font-size: 16px;
  font-weight: 500;
  text-decoration: none;
  border: 1px solid transparent;
  cursor: pointer;
  transition: transform 140ms ease-out, background-color 150ms ease-out, border-color 150ms ease-out;
}

.jyt-btn:active {
  transform: scale(0.985);
}

.jyt-btn--primary {
  background-color: var(--p-accent);
  color: var(--p-accent-ink);
}

.jyt-btn--secondary {
  background-color: transparent;
  color: var(--p-ink);
  border-color: var(--p-line);
}

.jyt-btn--inv {
  background-color: var(--p-inv-ink);
  color: var(--p-inv-bg);
}

.jyt-btn--xl {
  min-height: 56px;
  padding-inline: 32px;
  font-size: 18px;
}

.jyt-btn-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 28px;
}

.jyt-arrow {
  transition: transform 160ms ease-out;
}

/* Hero photo (100svh, full-bleed photograph, solid box on left 6 cols) */
.jyt-hero {
  position: relative;
  min-height: 100svh;
  padding-top: var(--nav-h);
  display: flex;
  flex-direction: column;
  background-color: var(--p-bg);
}

.jyt-hero__bg {
  width: 100%;
  height: 42svh;
  object-fit: cover;
  object-position: 60% 45%;
  display: block;
}

.jyt-hero__wrap {
  flex: 1;
  display: flex;
  align-items: center;
  padding-block: 32px 48px;
}

.jyt-hero__box {
  width: 100%;
  background-color: var(--p-bg);
}

.jyt-h1 {
  font-family: var(--font-display);
  font-size: clamp(38px, 5.2vw, 68px);
  font-weight: 400;
  line-height: 1.05;
  letter-spacing: -0.025em;
  color: var(--p-ink);
}

.jyt-hero__lead {
  margin-top: 20px;
  max-width: 46ch;
  font-size: clamp(16px, 1.3vw, 19px);
  line-height: 1.55;
  color: var(--p-ink);
}

@media (min-width: 1024px) {
  .jyt-hero {
    height: 100svh;
    justify-content: center;
  }

  .jyt-hero__bg {
    position: absolute;
    inset: var(--nav-h) 0 0 0;
    height: calc(100% - var(--nav-h));
    z-index: 0;
  }

  .jyt-hero__wrap {
    position: relative;
    z-index: 1;
    padding-block: 48px;
  }

  .jyt-hero__box {
    max-width: 600px;
    padding: 48px;
    border-radius: var(--r-lg);
    border: 1px solid var(--p-line);
  }
}

/* Hero entrance (once on load) */
@keyframes jytEnter {
  from {
    opacity: 0;
    transform: translateY(14px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.jyt-enter {
  animation: jytEnter 480ms cubic-bezier(0.22, 1, 0.36, 1) both;
}

/* Sections & grounds (surface-pairs) */
.jyt-section {
  min-height: 100svh;
  padding-block: 96px 64px;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  content-visibility: auto;
  contain-intrinsic-size: 1px 820px;
}

@media (min-width: 1024px) {
  .jyt-section {
    padding-block: 120px 80px;
  }
}

.jyt-ground-main {
  background-color: var(--p-bg);
}

.jyt-ground-surface {
  background-color: var(--p-surface);
}

.jyt-section-head {
  max-width: 680px;
  margin-bottom: 48px;
}

.jyt-h2 {
  font-family: var(--font-display);
  font-size: clamp(30px, 3.4vw, 46px);
  font-weight: 400;
  line-height: 1.12;
  letter-spacing: -0.022em;
  color: var(--p-ink);
}

.jyt-muted {
  color: var(--p-muted);
}

.jyt-lead-sm {
  margin-top: 16px;
  font-size: 17px;
  line-height: 1.6;
  color: var(--p-ink);
  max-width: 54ch;
}

.jyt-h3 {
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 500;
  line-height: 1.24;
  letter-spacing: -0.015em;
  color: var(--p-ink);
}

.jyt-body {
  font-size: 16px;
  line-height: 1.6;
  color: var(--p-ink);
  margin-top: 10px;
}

/* Services 2x2 grid */
.jyt-services-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 20px;
}

@media (min-width: 768px) {
  .jyt-services-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 24px;
  }
}

.jyt-card {
  background-color: var(--p-surface);
  border: 1px solid var(--p-line);
  border-radius: var(--r-lg);
  padding: 28px;
  transition: transform 180ms ease-out, border-color 180ms ease-out;
}

.jyt-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}

.jyt-card__code {
  font-size: 14px;
  color: var(--p-accent);
  font-weight: 500;
}

.jyt-card__meta {
  font-size: 13px;
  font-weight: 500;
  color: var(--p-muted);
}

/* Split layout */
.jyt-split {
  display: grid;
  grid-template-columns: 1fr;
  gap: 48px;
  align-items: start;
}

@media (min-width: 1024px) {
  .jyt-split {
    grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
    gap: 64px;
  }
}

.jyt-split__text {
  min-width: 0;
}

/* Clean rule-separated rows */
.jyt-rows {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--p-line);
}

.jyt-rows li {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  padding-block: 16px;
  border-bottom: 1px solid var(--p-line);
}

.jyt-rows__name {
  font-size: 16px;
  color: var(--p-ink);
}

.jyt-rows__val {
  font-size: 14px;
  color: var(--p-muted);
  white-space: nowrap;
}

/* App frame (SunatAuto preview) */
.jyt-app-frame {
  background: #ffffff;
  border: 1px solid var(--p-line);
  border-radius: var(--r-lg);
  overflow: hidden;
  min-width: 0;
}

.jyt-app-frame__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px;
  background: var(--p-bg);
  border-bottom: 1px solid var(--p-line);
}

.jyt-app-frame__title {
  font-size: 14px;
  font-weight: 500;
  color: var(--p-ink);
}

.jyt-app-frame__period {
  font-size: 13px;
  color: var(--p-muted);
}

.jyt-app-row {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 18px 20px;
}

@media (min-width: 640px) {
  .jyt-app-row {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
  }
}

.jyt-pill {
  font-size: 13px;
  font-weight: 500;
  padding: 4px 10px;
  border-radius: 6px;
}

.jyt-pill--ok {
  background: #e6f4f1;
  color: #0d5c55;
}

.jyt-pill--warn {
  background: #fef3c7;
  color: #92400e;
}

/* Dealt Moment: pinned-chapters (2 screens tall on desktop) */
.jyt-chapters {
  padding-block: 96px 64px;
}

@media (min-width: 1024px) {
  .jyt-chapters {
    height: 200svh;
    padding-block: 0;
  }

  .jyt-chapters__sticky {
    position: sticky;
    top: 0;
    height: 100svh;
    display: flex;
    align-items: center;
    padding-top: var(--nav-h);
  }
}

.jyt-chapters__grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 40px;
  align-items: center;
}

@media (min-width: 1024px) {
  .jyt-chapters__grid {
    grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
    gap: 64px;
  }
}

.jyt-steps {
  list-style: none;
  margin: 32px 0 0;
  padding: 0;
  border-top: 1px solid var(--p-line);
}

.jyt-step {
  border-bottom: 1px solid var(--p-line);
}

.jyt-step__btn {
  width: 100%;
  display: flex;
  align-items: flex-start;
  gap: 16px;
  padding: 20px 0;
  background: transparent;
  border: 0;
  cursor: pointer;
  color: var(--p-muted);
  transition: color 180ms ease-out;
}

.jyt-step.is-active .jyt-step__btn {
  color: var(--p-ink);
}

.jyt-step__num {
  font-size: 14px;
  font-weight: 500;
  color: var(--p-accent);
  padding-top: 2px;
}

.jyt-step__title {
  display: block;
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 500;
  letter-spacing: -0.015em;
}

.jyt-step__body {
  display: block;
  margin-top: 6px;
  font-size: 16px;
  line-height: 1.55;
  color: var(--p-muted);
}

.jyt-step.is-active .jyt-step__body {
  color: var(--p-ink);
}

.jyt-chapters__frame {
  position: relative;
  aspect-ratio: 4 / 3;
  border-radius: var(--r-lg);
  overflow: hidden;
  border: 1px solid var(--p-line);
  background: var(--p-surface);
}

.jyt-chapters__img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0;
  transform: scale(1.02);
  transition: opacity 320ms ease-out, transform 420ms ease-out;
}

.jyt-chapters__img.is-visible {
  opacity: 1;
  transform: scale(1);
}

/* Contact form */
.jyt-contact-facts {
  margin-top: 32px;
  border-top: 1px solid var(--p-line);
}

.jyt-contact-facts > div {
  padding-block: 16px;
  border-bottom: 1px solid var(--p-line);
}

.jyt-contact-facts dt {
  font-size: 13px;
  font-weight: 500;
  color: var(--p-muted);
}

.jyt-contact-facts dd {
  margin-top: 4px;
  font-size: 16px;
  color: var(--p-ink);
}

.jyt-inline-link {
  color: var(--p-accent);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.jyt-form-card {
  background: var(--p-bg);
  border: 1px solid var(--p-line);
  border-radius: var(--r-lg);
  padding: 28px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.jyt-field-label {
  display: block;
  font-size: 14px;
  font-weight: 500;
  color: var(--p-ink);
  margin-bottom: 6px;
}

.jyt-input {
  width: 100%;
  min-height: 44px;
  border-radius: var(--r-btn);
  border: 1px solid var(--p-line);
  background: #ffffff;
  color: var(--p-ink);
  padding: 10px 14px;
  font-size: 16px;
}

.jyt-field-error {
  margin-top: 6px;
  font-size: 13px;
  color: #b91c1c;
}

/* Compact dark footer */
.jyt-closing {
  background-color: var(--p-inv-bg);
  color: var(--p-inv-ink);
  padding-block: 56px calc(28px + env(safe-area-inset-bottom));
}

.jyt-closing__wrap {
  display: flex;
  flex-direction: column;
  gap: 36px;
}

.jyt-close-type {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding-bottom: 32px;
  border-bottom: 1px solid var(--p-inv-line);
}

.jyt-close-type__h {
  font-family: var(--font-display);
  font-size: clamp(26px, 3.2vw, 38px);
  font-weight: 400;
  line-height: 1.12;
  letter-spacing: -0.02em;
}

.jyt-footer-cols {
  display: grid;
  grid-template-columns: 1fr;
  gap: 28px;
}

@media (min-width: 768px) {
  .jyt-footer-cols {
    grid-template-columns: 1.4fr 1fr 1fr 1.2fr;
    gap: 32px;
  }
}

.jyt-footer-lede {
  margin-top: 10px;
  max-width: 34ch;
  font-size: 14px;
  line-height: 1.55;
  color: var(--p-inv-muted);
}

.jyt-socials {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 16px;
}

.jyt-social-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 8px;
  border: 1px solid var(--p-inv-line);
  color: var(--p-inv-ink);
  transition: background-color 150ms ease-out, border-color 150ms ease-out;
}

.jyt-footer-col h3 {
  font-size: 13px;
  font-weight: 500;
  color: var(--p-inv-muted);
  margin-bottom: 10px;
}

.jyt-footer-col ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.jyt-footer-col li,
.jyt-footer-col a {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  font-size: 14px;
  color: var(--p-inv-ink);
  text-decoration: none;
}

.jyt-reclamaciones {
  margin-top: 4px;
  padding: 6px 10px;
  border-radius: 6px;
  border: 1px solid var(--p-inv-line);
  background: var(--p-inv-surface);
  font-size: 13px !important;
  font-weight: 500;
}

.jyt-payments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.jyt-pay-badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 9px;
  border-radius: 5px;
  border: 1px solid var(--p-inv-line);
  background: var(--p-inv-surface);
  font-size: 12px;
  font-weight: 500;
  color: var(--p-inv-ink);
}

.jyt-footer-legal {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid var(--p-inv-line);
  font-size: 13px;
  color: var(--p-inv-muted);
}

/* Hover micro-interactions strictly on fine pointer devices */
@media (hover: hover) and (pointer: fine) {
  .jyt-nav__link:hover::after {
    transform: scaleX(1);
  }

  .jyt-mega__col a:hover {
    background: var(--p-surface);
  }

  .jyt-btn--primary:hover {
    background-color: var(--p-accent-hover);
  }

  .jyt-btn--secondary:hover {
    border-color: var(--p-ink);
    background-color: rgba(31, 48, 56, 0.04);
  }

  .jyt-btn--inv:hover {
    background-color: #ffffff;
  }

  .jyt-btn:hover .jyt-arrow {
    transform: translateX(3px);
  }

  .jyt-card:hover {
    transform: translateY(-2px);
    border-color: rgba(31, 48, 56, 0.28);
  }

  .jyt-chapters__frame:hover .jyt-chapters__img.is-visible {
    transform: scale(1.025);
  }

  .jyt-footer-col a:hover {
    text-decoration: underline;
    text-underline-offset: 3px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .jyt-enter {
    animation: none;
  }
}
</style>
