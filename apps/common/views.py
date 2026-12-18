"""Gateway health and API root views."""

from datetime import datetime, timezone

from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import HealthResponseSerializer


class HealthCheckView(APIView):
    """Liveness and database readiness endpoint."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Gateway & Observability"],
        summary="Service health check",
        responses={200: HealthResponseSerializer},
    )
    def get(self, request):
        db_status = "ok"
        http_status = status.HTTP_200_OK
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:
            db_status = "error"
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE

        return Response(
            {
                "status": "healthy" if db_status == "ok" else "degraded",
                "service": "kisii-library-backend-django",
                "version": "1.0.0",
                "database": db_status,
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            status=http_status,
        )


class RootHealthCheckView(HealthCheckView):
    """Unversioned liveness probe excluded from OpenAPI to avoid duplicate operationId."""

    @extend_schema(exclude=True)
    def get(self, request):
        return super().get(request)


class APIRootView(APIView):
    """API v1 discovery endpoint listing contract endpoints and documentation."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Gateway & Observability"],
        summary="API v1 root discovery",
        responses={200: {"type": "object"}},
    )
    def get(self, request):
        return Response(
            {
                "service": "Kisii University Library Management System API",
                "framework": "Django REST Framework",
                "version": "1.0.0",
                "docs": {
                    "openapi_schema": request.build_absolute_uri("/api/schema/"),
                    "swagger_ui": request.build_absolute_uri("/api/docs/"),
                    "redoc": request.build_absolute_uri("/api/redoc/"),
                },
                "endpoints": {
                    "health": request.build_absolute_uri("/api/v1/health/"),
                    "auth": request.build_absolute_uri("/api/v1/auth/"),
                    "books": request.build_absolute_uri("/api/v1/books/"),
                    "categories": request.build_absolute_uri("/api/v1/categories/"),
                    "authors": request.build_absolute_uri("/api/v1/authors/"),
                    "members": request.build_absolute_uri("/api/v1/members/"),
                    "loans": request.build_absolute_uri("/api/v1/loans/"),
                    "reservations": request.build_absolute_uri("/api/v1/reservations/"),
                    "fines": request.build_absolute_uri("/api/v1/fines/"),
                    "payments": request.build_absolute_uri("/api/v1/payments/mpesa/transactions/"),
                    "ai_search": request.build_absolute_uri("/api/v1/ai/search/"),
                    "notifications": request.build_absolute_uri("/api/v1/notifications/"),
                    "ops_metrics": request.build_absolute_uri("/api/v1/ops/metrics/"),
                    "admin": request.build_absolute_uri("/admin/"),
                },
                "health": request.build_absolute_uri("/api/v1/health/"),
            }
        )


class RootAPIRootView(APIRootView):
    """Root `/` landing endpoint excluded from OpenAPI to avoid duplicate operationId."""

    @extend_schema(exclude=True)
    def get(self, request):
        return super().get(request)
