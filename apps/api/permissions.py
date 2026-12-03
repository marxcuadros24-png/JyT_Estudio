from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.core.models import Company, CompanyMembership, RolEmpresa


def authorized_companies_qs(user: Any) -> QuerySet[Company]:
    """Devuelve únicamente las empresas a las que el usuario tiene acceso asignado."""
    if not user or not user.is_authenticated:
        return Company.objects.none()
    if user.is_superuser:
        return Company.objects.all()
    return Company.objects.filter(memberships__user=user).distinct()


def get_user_company_role(user: Any, company: Company) -> str | None:
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return RolEmpresa.ADMIN.value
    membership = CompanyMembership.objects.filter(user=user, company=company).first()
    return membership.rol if membership is not None else None


def get_authorized_company(
    user: Any,
    company_id: int,
    *,
    require_write: bool = False,
    require_admin: bool = False,
) -> Company:
    """Valida membresía y rol sin filtrar si un company_id inexistente o ajeno existe."""
    if user.is_superuser:
        return get_object_or_404(Company, pk=company_id)

    membership = (
        CompanyMembership.objects.select_related("company")
        .filter(user=user, company_id=company_id)
        .first()
    )
    if membership is None:
        raise PermissionDenied("No tiene permisos para acceder a esta empresa.")
    if require_admin and membership.rol != RolEmpresa.ADMIN:
        raise PermissionDenied("Solo administradores de esta empresa pueden realizar esta acción.")
    if require_write and not membership.can_write:
        raise PermissionDenied("Su rol en esta empresa es de solo lectura.")
    return membership.company
