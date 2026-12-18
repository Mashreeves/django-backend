"""URL routing for Architecture 5: M-Pesa Payments."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import MpesaCallbackWebhookView, MpesaTransactionViewSet, STKPushInitiateView

router = DefaultRouter()
router.register(r"mpesa/transactions", MpesaTransactionViewSet, basename="mpesa-transaction")

urlpatterns = [
    path("mpesa/stk-push/", STKPushInitiateView.as_view(), name="mpesa-stk-push"),
    path("mpesa/callback/", MpesaCallbackWebhookView.as_view(), name="mpesa-callback"),
    path("", include(router.urls)),
]
