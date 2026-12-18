"""ORM Models for AI Chatbot sessions/messages and AI interaction telemetry."""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedUUIDModel


class ChatSession(TimeStampedUUIDModel):
    """Persistent conversational session for the Library AI Assistant."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_chat_sessions",
    )
    title = models.CharField(max_length=200, default="Library Assistant Chat")
    is_active = models.BooleanField(default=True, db_index=True)
    context_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "ai_chat_session"
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"ChatSession({self.user.email}: {self.title})"


class ChatMessage(TimeStampedUUIDModel):
    """Individual message turn within an AI chatbot session."""

    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"
        SYSTEM = "system", "System"

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=20, choices=Role.choices, db_index=True)
    content = models.TextField()
    intent = models.CharField(max_length=64, blank=True, db_index=True)
    referenced_books = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "ai_chat_message"
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["session", "created_at"], name="idx_chat_msg_session_created"),
        ]

    def __str__(self) -> str:
        return f"ChatMessage({self.role}: {self.content[:40]})"


class AIInteractionLog(TimeStampedUUIDModel):
    """Audit log for AI feature invocations and latency observability."""

    class Feature(models.TextChoices):
        RECOMMENDATIONS = "recommendations", "Personalized Recommendations"
        SMART_SEARCH = "smart_search", "Natural Language Smart Search"
        DEMAND_FORECAST = "demand_forecast", "Demand Forecasting"
        AUTO_CATEGORIZE = "auto_categorize", "Auto-Categorization"
        CHATBOT = "chatbot", "Chatbot Support"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_logs",
    )
    feature = models.CharField(max_length=32, choices=Feature.choices, db_index=True)
    input_payload = models.JSONField(default=dict, blank=True)
    output_summary = models.JSONField(default=dict, blank=True)
    latency_ms = models.FloatField(default=0.0)

    class Meta:
        db_table = "ai_interaction_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["feature", "created_at"], name="idx_ai_log_feature_created"),
        ]
