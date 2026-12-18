"""DRF Views for Operational Observability Metrics and On-Demand Job Triggers."""

from decimal import Decimal

from django.db.models import Sum
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import IsAdmin, IsLibrarianOrAdmin
from apps.catalog.models import Author, Book, Category
from apps.circulation.models import Fine, Loan, Reservation
from apps.members.models import Member
from apps.notifications.models import Notification
from apps.payments.models import MpesaTransaction

from .models import JobExecutionLog
from .serializers import JobExecutionLogSerializer, TriggerJobSerializer
from .tasks import JOB_REGISTRY


class SystemMetricsView(APIView):
    permission_classes = [IsLibrarianOrAdmin]

    @extend_schema(
        tags=["Gateway & Observability"],
        summary="Live operational metrics across all library domains (Staff)",
        responses={200: {"type": "object"}},
    )
    def get(self, request):
        unpaid_fines = sum(
            (f.balance_due for f in Fine.objects.filter(status__in=[Fine.Status.UNPAID, Fine.Status.PARTIALLY_PAID])),
            Decimal("0.00"),
        )
        mpesa_total = (
            MpesaTransaction.objects.filter(status=MpesaTransaction.Status.COMPLETED).aggregate(s=Sum("amount"))["s"]
            or Decimal("0.00")
        )
        return Response(
            {
                "users": {"total": User.objects.count(), "active": User.objects.filter(is_active=True).count()},
                "catalog": {
                    "categories": Category.objects.count(),
                    "authors": Author.objects.count(),
                    "books": Book.objects.count(),
                    "total_copies": Book.objects.aggregate(s=Sum("total_copies"))["s"] or 0,
                    "available_copies": Book.objects.aggregate(s=Sum("available_copies"))["s"] or 0,
                },
                "members": {
                    "total": Member.objects.count(),
                    "active": Member.objects.filter(status=Member.Status.ACTIVE).count(),
                },
                "circulation": {
                    "active_loans": Loan.objects.filter(status=Loan.Status.ACTIVE).count(),
                    "overdue_loans": Loan.objects.filter(status=Loan.Status.OVERDUE).count(),
                    "pending_reservations": Reservation.objects.filter(status=Reservation.Status.PENDING).count(),
                    "ready_reservations": Reservation.objects.filter(status=Reservation.Status.READY).count(),
                    "unpaid_fines_kes": f"{unpaid_fines:.2f}",
                },
                "payments": {
                    "mpesa_completed_count": MpesaTransaction.objects.filter(status=MpesaTransaction.Status.COMPLETED).count(),
                    "mpesa_completed_kes": f"{mpesa_total:.2f}",
                },
                "notifications": {
                    "total": Notification.objects.count(),
                    "sent": Notification.objects.filter(status=Notification.Status.SENT).count(),
                    "failed": Notification.objects.filter(status=Notification.Status.FAILED).count(),
                },
                "jobs": {
                    "total_runs": JobExecutionLog.objects.count(),
                    "failed_runs": JobExecutionLog.objects.filter(status=JobExecutionLog.Status.FAILED).count(),
                },
            }
        )


class TriggerScheduledJobView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(
        tags=["Gateway & Observability"],
        summary="Manually trigger a scheduled background job (Admin)",
        request=TriggerJobSerializer,
        responses={200: {"type": "object"}},
    )
    def post(self, request):
        serializer = TriggerJobSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job_key = serializer.validated_data["job"]
        keys = list(JOB_REGISTRY.keys()) if job_key == "all" else [job_key]
        results = {}
        for k in keys:
            results[k] = JOB_REGISTRY[k](
                trigger_source=JobExecutionLog.TriggerSource.MANUAL_API,
                triggered_by=request.user,
            )
        return Response({"triggered": keys, "results": results}, status=status.HTTP_200_OK)


@extend_schema_view(
    list=extend_schema(tags=["Gateway & Observability"], summary="List background job execution logs (Staff)"),
    retrieve=extend_schema(tags=["Gateway & Observability"], summary="Retrieve job execution log (Staff)"),
)
class JobExecutionLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = JobExecutionLog.objects.all()
    serializer_class = JobExecutionLogSerializer
    permission_classes = [IsLibrarianOrAdmin]
    filterset_fields = ["job_name", "status", "trigger_source"]
    ordering_fields = ["started_at", "duration_ms"]
