from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.crypto import CredentialCipher, get_cipher


@dataclass(frozen=True, slots=True)
class SunatCompanyCredentials:
    ruc: str
    client_id: str
    client_secret: str
    usuario_sol: str
    clave_sol: str

    @property
    def oauth_username(self) -> str:
        """SUNAT OAuth2 requiere RUC + usuario SOL concatenados."""
        return f"{self.ruc}{self.usuario_sol}"


class Moneda(models.TextChoices):
    PEN = "PEN", "Soles (PEN)"
    USD = "USD", "Dólares (USD)"


class EstadoJobRun(models.TextChoices):
    RUNNING = "RUNNING", "En ejecución"
    OK = "OK", "OK"
    ADVERTENCIA = "ADVERTENCIA", "Advertencia"
    ERROR = "ERROR", "Error"


class Company(models.Model):
    ruc = models.CharField(max_length=11, unique=True)
    razon_social = models.CharField(max_length=255)
    sunat_client_id_enc = models.TextField()
    sunat_client_secret_enc = models.TextField()
    sunat_user_enc = models.TextField()
    sunat_pass_enc = models.TextField()
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "companies"
        verbose_name = "Empresa"
        verbose_name_plural = "Empresas"
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.ruc} - {self.razon_social}"

    def set_sunat_credentials(
        self,
        *,
        client_id: str,
        client_secret: str,
        usuario_sol: str,
        clave_sol: str,
        cipher: CredentialCipher | None = None,
    ) -> None:
        enc = cipher or get_cipher()
        self.sunat_client_id_enc = enc.encrypt(client_id.strip())
        self.sunat_client_secret_enc = enc.encrypt(client_secret)
        self.sunat_user_enc = enc.encrypt(usuario_sol.strip())
        self.sunat_pass_enc = enc.encrypt(clave_sol)

    def get_sunat_credentials(self, cipher: CredentialCipher | None = None) -> SunatCompanyCredentials:
        dec = cipher or get_cipher()
        return SunatCompanyCredentials(
            ruc=self.ruc,
            client_id=dec.decrypt(self.sunat_client_id_enc),
            client_secret=dec.decrypt(self.sunat_client_secret_enc),
            usuario_sol=dec.decrypt(self.sunat_user_enc),
            clave_sol=dec.decrypt(self.sunat_pass_enc),
        )


class RolEmpresa(models.TextChoices):
    ADMIN = "ADMIN", "Administrador"
    CONTADOR = "CONTADOR", "Contador"
    LECTURA = "LECTURA", "Solo lectura"


class CompanyMembership(models.Model):
    """Asignación explícita de usuarios (contadores) a empresas permitidas."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="company_memberships",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    rol = models.CharField(
        max_length=15,
        choices=RolEmpresa.choices,
        default=RolEmpresa.CONTADOR,
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "company_memberships"
        verbose_name = "Asignación Usuario-Empresa"
        verbose_name_plural = "Asignaciones Usuario-Empresa"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "company"], name="uq_company_membership_user_comp"
            ),
        ]
        indexes = [
            models.Index(fields=["user", "rol"], name="ix_membership_user_rol"),
        ]

    @property
    def can_write(self) -> bool:
        return self.rol in (RolEmpresa.ADMIN, RolEmpresa.CONTADOR)

    def __str__(self) -> str:
        return f"{self.user} -> {self.company.ruc} [{self.rol}]"


class ExchangeRate(models.Model):
    fecha = models.DateField()
    moneda_origen = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.USD)
    moneda_destino = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.PEN)
    compra = models.DecimalField(max_digits=10, decimal_places=4)
    venta = models.DecimalField(max_digits=10, decimal_places=4)
    fuente = models.CharField(max_length=30, default="SUNAT")
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "exchange_rates"
        verbose_name = "Tipo de Cambio"
        verbose_name_plural = "Tipos de Cambio"
        ordering = ["-fecha"]
        constraints = [
            models.UniqueConstraint(
                fields=["fecha", "moneda_origen", "moneda_destino"],
                name="uq_exchange_rates_fecha_monedas",
            ),
            models.CheckConstraint(
                condition=Q(compra__gt=0) & Q(venta__gt=0),
                name="ck_exchange_rates_tasas_positivas",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.fecha} {self.moneda_origen}/{self.moneda_destino}: {self.venta}"


class JobRun(models.Model):
    company = models.ForeignKey(
        Company,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_runs",
    )
    job_name = models.CharField(max_length=64)
    estado = models.CharField(
        max_length=20,
        choices=EstadoJobRun.choices,
        default=EstadoJobRun.RUNNING,
    )
    registros_procesados = models.IntegerField(default=0)
    detalle = models.TextField(null=True, blank=True)
    error_fingerprint = models.CharField(max_length=64, null=True, blank=True)
    alerta_enviada = models.BooleanField(default=False)
    iniciado_en = models.DateTimeField(default=timezone.now)
    finalizado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "job_runs"
        verbose_name = "Ejecución de Job"
        verbose_name_plural = "Ejecuciones de Jobs"
        ordering = ["-iniciado_en"]
        indexes = [
            models.Index(fields=["job_name", "iniciado_en"], name="ix_job_runs_job_iniciado"),
            models.Index(fields=["company", "iniciado_en"], name="ix_job_runs_company_iniciado"),
            models.Index(
                fields=["estado", "alerta_enviada", "iniciado_en"], name="ix_job_runs_estado_alerta"
            ),
            models.Index(fields=["error_fingerprint", "iniciado_en"], name="ix_job_runs_fingerprint"),
        ]

    def __str__(self) -> str:
        return f"{self.job_name} [{self.estado}] ({self.iniciado_en:%Y-%m-%d %H:%M})"
