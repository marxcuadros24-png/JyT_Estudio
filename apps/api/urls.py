from __future__ import annotations

from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.api.views import (
    AllocationCancelView,
    AllocationListView,
    AuthCsrfView,
    AuthLoginView,
    AuthLogoutView,
    AuthMeView,
    CompanyAlertsView,
    CompanyDashboardView,
    CompanyDetailView,
    CompanyListCreateView,
    ComprobanteListView,
    ExcelReportDownloadView,
    JobRunDetailView,
    JobRunListView,
    JobTriggerView,
    ReviewQueueListView,
    ReviewQueueReconcileView,
    ReviewQueueResolveView,
    VoucherFileStatusView,
    VoucherListView,
    VoucherUploadView,
)

urlpatterns = [
    path("schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("auth/csrf/", AuthCsrfView.as_view(), name="api-auth-csrf"),
    path("auth/login/", AuthLoginView.as_view(), name="api-auth-login"),
    path("auth/logout/", AuthLogoutView.as_view(), name="api-auth-logout"),
    path("auth/me/", AuthMeView.as_view(), name="api-auth-me"),
    path("companies/", CompanyListCreateView.as_view(), name="api-company-list"),
    path("companies/<int:company_id>/", CompanyDetailView.as_view(), name="api-company-detail"),
    path(
        "companies/<int:company_id>/dashboard/",
        CompanyDashboardView.as_view(),
        name="api-company-dashboard",
    ),
    path(
        "companies/<int:company_id>/alerts/",
        CompanyAlertsView.as_view(),
        name="api-company-alerts",
    ),
    path(
        "companies/<int:company_id>/comprobantes/",
        ComprobanteListView.as_view(),
        name="api-comprobante-list",
    ),
    path(
        "companies/<int:company_id>/vouchers/",
        VoucherListView.as_view(),
        name="api-voucher-list",
    ),
    path(
        "companies/<int:company_id>/vouchers/upload/",
        VoucherUploadView.as_view(),
        name="api-voucher-upload",
    ),
    path(
        "companies/<int:company_id>/vouchers/files/<int:file_id>/",
        VoucherFileStatusView.as_view(),
        name="api-voucher-file-status",
    ),
    path(
        "companies/<int:company_id>/review-queue/",
        ReviewQueueListView.as_view(),
        name="api-review-list",
    ),
    path(
        "companies/<int:company_id>/review-queue/<int:item_id>/reconcile/",
        ReviewQueueReconcileView.as_view(),
        name="api-review-reconcile",
    ),
    path(
        "companies/<int:company_id>/review-queue/<int:item_id>/resolve/",
        ReviewQueueResolveView.as_view(),
        name="api-review-resolve",
    ),
    path(
        "companies/<int:company_id>/allocations/",
        AllocationListView.as_view(),
        name="api-allocation-list",
    ),
    path(
        "companies/<int:company_id>/allocations/<int:allocation_id>/cancel/",
        AllocationCancelView.as_view(),
        name="api-allocation-cancel",
    ),
    path(
        "companies/<int:company_id>/jobs/runs/",
        JobRunListView.as_view(),
        name="api-job-runs",
    ),
    path(
        "companies/<int:company_id>/jobs/runs/<int:run_id>/",
        JobRunDetailView.as_view(),
        name="api-job-run-detail",
    ),
    path(
        "companies/<int:company_id>/jobs/trigger/",
        JobTriggerView.as_view(),
        name="api-job-trigger",
    ),
    path(
        "companies/<int:company_id>/reports/excel/",
        ExcelReportDownloadView.as_view(),
        name="api-report-excel",
    ),
]
