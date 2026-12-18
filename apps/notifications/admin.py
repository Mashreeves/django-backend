from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("channel", "notification_type", "recipient_address", "status", "provider", "sent_at")
    list_filter = ("channel", "notification_type", "status")
    search_fields = ("recipient_address", "subject", "message")
