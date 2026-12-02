from __future__ import annotations

from getpass import getpass
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.core.crypto import CryptoError, get_cipher
from apps.core.models import Company
from apps.vouchers.validators import validate_ruc_mod11


class Command(BaseCommand):
    help = "Registra o actualiza una empresa cifrando sus credenciales SUNAT con Fernet."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--ruc", required=True, help="RUC de 11 dígitos del contribuyente")
        parser.add_argument("--razon-social", required=True, help="Razón social de la empresa")
        parser.add_argument("--client-id", help="SUNAT API SIRE client_id")
        parser.add_argument("--client-secret", help="SUNAT API SIRE client_secret")
        parser.add_argument("--usuario-sol", help="Usuario SOL (sin RUC)")
        parser.add_argument("--clave-sol", help="Clave SOL")
        parser.add_argument("--inactivo", action="store_true", help="Registrar empresa como inactiva")

    def handle(self, *args: Any, **options: Any) -> None:
        ruc = str(options["ruc"]).strip()
        if not validate_ruc_mod11(ruc):
            raise CommandError(f"RUC inválido (módulo 11): {ruc}")

        razon_social = " ".join(str(options["razon_social"]).split())
        if not razon_social:
            raise CommandError("La razón social no puede estar vacía.")

        client_id = options["client_id"] or input("SUNAT client_id: ").strip()
        client_secret = options["client_secret"] or getpass("SUNAT client_secret: ")
        usuario_sol = options["usuario_sol"] or input("Usuario SOL: ").strip()
        clave_sol = options["clave_sol"] or getpass("Clave SOL: ")

        try:
            cipher = get_cipher()
            company = Company.objects.filter(ruc=ruc).first()
            created = company is None
            if company is None:
                company = Company(ruc=ruc)
            company.razon_social = razon_social
            company.activo = not bool(options["inactivo"])
            company.set_sunat_credentials(
                client_id=client_id,
                client_secret=client_secret,
                usuario_sol=usuario_sol,
                clave_sol=clave_sol,
                cipher=cipher,
            )
            company.save()
        except CryptoError as exc:
            raise CommandError(f"Error de cifrado: {exc}") from exc

        action = "registrada" if created else "actualizada"
        self.stdout.write(
            self.style.SUCCESS(
                f"Empresa {action}: id={company.pk} ruc={company.ruc} "
                f"razon_social='{company.razon_social}' activo={company.activo}"
            )
        )
