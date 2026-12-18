"""Root URL configuration for the Library Management System API."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.common.views import APIRootView, HealthCheckView, RootAPIRootView, RootHealthCheckView
from apps.integrations.views import RootStudentRegistryVerifyAliasView

urlpatterns = [
    path("", RootAPIRootView.as_view(), name="root"),
    path("admin/", admin.site.urls),
    path("health/", RootHealthCheckView.as_view(), name="health-check"),
    # Root contract alias for student registry verification
    path(
        "external/students/<path:reg_no>/verify",
        RootStudentRegistryVerifyAliasView.as_view(),
        name="root-external-student-verify",
    ),
    path(
        "external/students/<path:reg_no>/verify/",
        RootStudentRegistryVerifyAliasView.as_view(),
        name="root-external-student-verify-slash",
    ),
    # OpenAPI 3.0 Contract & Interactive Docs
    path("api/schema/", SpectacularAPIView.as_view(), name="openapi-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="openapi-schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="openapi-schema"), name="redoc"),
    # API v1 root & health
    path("api/v1/", APIRootView.as_view(), name="api-v1-root"),
    path("api/v1/health/", HealthCheckView.as_view(), name="api-v1-health"),
    # Architecture 2: Authentication & Authorization
    path("api/v1/auth/", include("apps.accounts.urls")),
    # Architecture 3 & 4: Core Library Catalog (Categories, Authors, Books)
    path("api/v1/", include("apps.catalog.urls")),
    # Architecture 3 & 4: Library Members
    path("api/v1/", include("apps.members.urls")),
    # Architecture 3 & 4: Circulation (Loans, Reservations, Fines)
    path("api/v1/", include("apps.circulation.urls")),
    # Architecture 5: Payments Integration (M-Pesa Daraja)
    path("api/v1/payments/", include("apps.payments.urls")),
    # Architecture 6: External & Mocked Integrations
    path("api/v1/external/", include("apps.integrations.urls")),
    # Architecture 7: AI Features (/api/v1/ai/*)
    path("api/v1/ai/", include("apps.ai_features.urls")),
    # Architecture 8: Notifications (Email & SMS)
    path("api/v1/", include("apps.notifications.urls")),
    # Architecture 9: Background Jobs & Observability
    path("api/v1/ops/", include("apps.jobs.urls")),
]
