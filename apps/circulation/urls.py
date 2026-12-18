"""URL routing for Circulation endpoints (Loans, Reservations, Fines)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import FineViewSet, LoanViewSet, ReservationViewSet

router = DefaultRouter()
router.register(r"loans", LoanViewSet, basename="loan")
router.register(r"reservations", ReservationViewSet, basename="reservation")
router.register(r"fines", FineViewSet, basename="fine")

urlpatterns = [
    path("", include(router.urls)),
]
