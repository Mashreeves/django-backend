"""URL routing for Architecture 2: Authentication, OAuth2, API Keys & RBAC."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    APIKeyViewSet,
    ChangePasswordView,
    CustomTokenRefreshView,
    LoginView,
    LogoutView,
    MeView,
    OAuth2ClientViewSet,
    OAuth2TokenView,
    RegisterView,
    UserManagementViewSet,
)

router = DefaultRouter()
router.register(r"api-keys", APIKeyViewSet, basename="api-key")
router.register(r"oauth/clients", OAuth2ClientViewSet, basename="oauth2-client")
router.register(r"users", UserManagementViewSet, basename="user")

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("token/refresh/", CustomTokenRefreshView.as_view(), name="auth-token-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("oauth/token/", OAuth2TokenView.as_view(), name="auth-oauth-token"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("", include(router.urls)),
]
