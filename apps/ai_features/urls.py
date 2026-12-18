"""URL routing for Architecture 7: AI Features (/api/v1/ai/*)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AIAutoCategorizeView,
    AIChatbotView,
    AIDemandForecastView,
    AIRecommendationsView,
    AISmartSearchView,
    ChatSessionViewSet,
)

router = DefaultRouter()
router.register(r"chat/sessions", ChatSessionViewSet, basename="ai-chat-session")

urlpatterns = [
    path("recommendations/", AIRecommendationsView.as_view(), name="ai-recommendations"),
    path("search/", AISmartSearchView.as_view(), name="ai-smart-search"),
    path("demand-forecast/", AIDemandForecastView.as_view(), name="ai-demand-forecast"),
    path("categorize/", AIAutoCategorizeView.as_view(), name="ai-auto-categorize"),
    path("chat/", AIChatbotView.as_view(), name="ai-chat"),
    path("", include(router.urls)),
]
