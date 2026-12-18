"""DRF Serializers for Notifications."""

from rest_framework import serializers

from apps.accounts.models import User
from apps.members.models import Member

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            "id",
            "recipient_user",
            "recipient_member",
            "channel",
            "notification_type",
            "recipient_address",
            "subject",
            "message",
            "status",
            "provider",
            "provider_response",
            "error_message",
            "retry_count",
            "sent_at",
            "read_at",
            "metadata",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class SendNotificationSerializer(serializers.Serializer):
    channel = serializers.ChoiceField(choices=Notification.Channel.choices, default=Notification.Channel.EMAIL)
    notification_type = serializers.ChoiceField(
        choices=Notification.NotificationType.choices,
        default=Notification.NotificationType.GENERAL,
    )
    recipient_user_id = serializers.PrimaryKeyRelatedField(
        source="recipient_user",
        queryset=User.objects.all(),
        required=False,
        allow_null=True,
    )
    recipient_member_id = serializers.PrimaryKeyRelatedField(
        source="recipient_member",
        queryset=Member.objects.all(),
        required=False,
        allow_null=True,
    )
    recipient_address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    subject = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    message = serializers.CharField()
    metadata = serializers.JSONField(required=False, default=dict)

    def validate(self, attrs):
        address = attrs.get("recipient_address")
        user = attrs.get("recipient_user")
        member = attrs.get("recipient_member")
        channel = attrs["channel"]

        if member and not user:
            user = member.user
            attrs["recipient_user"] = user

        if not address:
            if channel == Notification.Channel.EMAIL and user and user.email:
                address = user.email
            elif channel == Notification.Channel.SMS:
                address = (member.phone_number if member else "") or (user.phone_number if user else "")
            elif channel == Notification.Channel.IN_APP and user:
                address = user.email or str(user.id)

        if not address:
            raise serializers.ValidationError({"recipient_address": "Could not determine recipient address for channel."})
        attrs["recipient_address"] = address
        return attrs
