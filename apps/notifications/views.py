"""DRF ViewSet for Notification Delivery Logs and Dispatch."""

from django.db.models import Count
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsLibrarianOrAdmin, IsOwnerOrStaff

from .models import Notification
from .serializers import NotificationSerializer, SendNotificationSerializer
from .services import dispatch_notification, send_notification


@extend_schema_view(
    list=extend_schema(tags=["Notifications"], summary="List notification logs"),
    retrieve=extend_schema(tags=["Notifications"], summary="Retrieve notification delivery log"),
)
class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Notification.objects.select_related("recipient_user", "recipient_member").all()
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filterset_fields = ["channel", "notification_type", "status", "recipient_member"]
    search_fields = ["recipient_address", "subject", "message"]
    ordering_fields = ["created_at", "sent_at", "status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        qs = Notification.objects.select_related("recipient_user", "recipient_member")
        if self.request.user.is_library_staff:
            return qs
        return qs.filter(recipient_user=self.request.user)

    @extend_schema(
        tags=["Notifications"],
        summary="Send an Email, SMS, or In-App notification (Staff)",
        request=SendNotificationSerializer,
        responses={201: NotificationSerializer},
    )
    @action(detail=False, methods=["post"], permission_classes=[IsLibrarianOrAdmin])
    def send(self, request):
        serializer = SendNotificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        notif = send_notification(
            channel=data["channel"],
            notification_type=data["notification_type"],
            recipient_address=data["recipient_address"],
            subject=data.get("subject", ""),
            message=data["message"],
            recipient_user=data.get("recipient_user"),
            recipient_member=data.get("recipient_member"),
            metadata=data.get("metadata", {}),
        )
        return Response(NotificationSerializer(notif).data, status=status.HTTP_201_CREATED)

    @extend_schema(tags=["Notifications"], summary="Mark notification as read", responses={200: NotificationSerializer})
    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        notif = self.get_object()
        notif.status = Notification.Status.READ
        notif.read_at = timezone.now()
        notif.save(update_fields=["status", "read_at", "updated_at"])
        return Response(NotificationSerializer(notif).data)

    @extend_schema(tags=["Notifications"], summary="Retry a failed notification (Staff)", responses={200: NotificationSerializer})
    @action(detail=True, methods=["post"], permission_classes=[IsLibrarianOrAdmin])
    def retry(self, request, pk=None):
        notif = self.get_object()
        updated = dispatch_notification(notif)
        return Response(NotificationSerializer(updated).data)

    @extend_schema(tags=["Notifications"], summary="Notification delivery statistics")
    @action(detail=False, methods=["get"])
    def stats(self, request):
        qs = self.get_queryset()
        by_status = {row["status"]: row["count"] for row in qs.values("status").annotate(count=Count("id"))}
        by_channel = {row["channel"]: row["count"] for row in qs.values("channel").annotate(count=Count("id"))}
        return Response(
            {
                "total": qs.count(),
                "by_status": by_status,
                "by_channel": by_channel,
            }
        )
