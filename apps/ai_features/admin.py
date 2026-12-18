from django.contrib import admin

from .models import AIInteractionLog, ChatMessage, ChatSession


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "is_active", "updated_at")
    search_fields = ("title", "user__email")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("session", "role", "intent", "created_at")
    list_filter = ("role", "intent")


@admin.register(AIInteractionLog)
class AIInteractionLogAdmin(admin.ModelAdmin):
    list_display = ("feature", "user", "latency_ms", "created_at")
    list_filter = ("feature",)
