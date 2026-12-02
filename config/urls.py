from __future__ import annotations

from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "SunatAuto V1 — Estudio Contable"
admin.site.site_title = "SunatAuto Admin"
admin.site.index_title = "Panel de Automatización Contable"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.api.urls")),
]
