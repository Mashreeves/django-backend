"""URL routing for Architecture 6: External & Mocked Integrations."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ISBNImportBookView,
    ISBNLookupView,
    MockStudentRecordViewSet,
    RootStudentRegistryVerifyAliasView,
    StudentRegistryVerifyView,
)

router = DefaultRouter()
router.register(r"mock-students", MockStudentRecordViewSet, basename="mock-student")

urlpatterns = [
    path("students/<path:reg_no>/verify/", StudentRegistryVerifyView.as_view(), name="external-student-verify-slash"),
    path("students/<path:reg_no>/verify", RootStudentRegistryVerifyAliasView.as_view(), name="external-student-verify"),
    path("isbn/<str:isbn>/import/", ISBNImportBookView.as_view(), name="external-isbn-import"),
    path("isbn/<str:isbn>/", ISBNLookupView.as_view(), name="external-isbn-lookup"),
    path("", include(router.urls)),
]
