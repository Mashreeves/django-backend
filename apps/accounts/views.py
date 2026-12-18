"""Views for Architecture 2: Auth (JWT & OAuth2), API Keys & RBAC User Management."""

from django.conf import settings
from django.contrib.auth import authenticate
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import parsers, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from .models import APIKey, OAuth2Client, User
from .permissions import IsAdmin, IsLibrarianOrAdmin
from .serializers import (
    APIKeyCreateSerializer,
    APIKeySerializer,
    AdminUserWriteSerializer,
    ChangePasswordSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    LogoutSerializer,
    OAuth2ClientCreateSerializer,
    OAuth2ClientSerializer,
    OAuth2TokenRequestSerializer,
    OAuth2TokenResponseSerializer,
    RegisterResponseSerializer,
    RegisterSerializer,
    UserSerializer,
)


def _issue_jwt_pair(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["email"] = user.email
    access = refresh.access_token
    access["role"] = user.role
    access["email"] = user.email
    expires_in = int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds())
    return {
        "access": str(access),
        "refresh": str(refresh),
        "token_type": "Bearer",
        "expires_in": expires_in,
    }


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Authentication"],
        summary="Register a new library member account",
        request=RegisterSerializer,
        responses={201: RegisterResponseSerializer},
        examples=[
            OpenApiExample(
                "Register Student",
                value={
                    "email": "student.demo@kisiiuniversity.ac.ke",
                    "username": "student_demo",
                    "first_name": "Jane",
                    "last_name": "Wanjiku",
                    "reg_no": "IN13/00555/24",
                    "phone_number": "0712345678",
                    "password": "Student@12345",
                    "password_confirm": "Student@12345",
                },
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        tokens = _issue_jwt_pair(user)
        return Response(
            {
                "user": UserSerializer(user).data,
                "tokens": tokens,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Authentication"],
        summary="Login with email/username and password to obtain JWT tokens",
        request=LoginSerializer,
        responses={200: LoginResponseSerializer},
        examples=[
            OpenApiExample(
                "Seeded Admin Login",
                value={
                    "email": "admin@kisiiuniversity.ac.ke",
                    "password": "Admin@12345",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Seeded Student Login",
                value={
                    "email": "brian.atambo@kisiiuniversity.ac.ke",
                    "password": "Student@12345",
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        tokens = _issue_jwt_pair(user)
        return Response(
            {
                "user": UserSerializer(user).data,
                **tokens,
            },
            status=status.HTTP_200_OK,
        )


class CustomTokenRefreshView(TokenRefreshView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Authentication"], summary="Refresh JWT access token")
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["Authentication"],
        summary="Logout and blacklist refresh token",
        request=LogoutSerializer,
        responses={204: None},
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            serializer.save()
        except TokenError as exc:
            raise ValidationError({"refresh": f"Invalid or expired token: {exc}"}) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class OAuth2TokenView(APIView):
    """RFC 6749 compatible OAuth 2.0 token endpoint supporting password, client_credentials, and refresh_token."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    parser_classes = [parsers.JSONParser, parsers.FormParser]

    @extend_schema(
        tags=["Authentication"],
        summary="OAuth 2.0 token endpoint (password, client_credentials, refresh_token)",
        request=OAuth2TokenRequestSerializer,
        responses={200: OAuth2TokenResponseSerializer},
        examples=[
            OpenApiExample(
                "Password Grant",
                value={
                    "grant_type": "password",
                    "username": "admin@kisiiuniversity.ac.ke",
                    "password": "Admin@12345",
                },
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = OAuth2TokenRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        grant_type = data["grant_type"]
        expires_in = int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds())

        if grant_type == "password":
            username = data.get("username")
            password = data.get("password")
            if not username or not password:
                raise ValidationError("username and password are required for grant_type=password.")
            user_obj = (
                User.objects.filter(email__iexact=username).first()
                or User.objects.filter(username__iexact=username).first()
            )
            if not user_obj:
                raise AuthenticationFailed("Invalid resource owner credentials.")
            user = authenticate(request=request, email=user_obj.email, password=password)
            if user is None or not user.is_active:
                raise AuthenticationFailed("Invalid resource owner credentials.")
            pair = _issue_jwt_pair(user)
            return Response(
                {
                    "access_token": pair["access"],
                    "token_type": "Bearer",
                    "expires_in": expires_in,
                    "refresh_token": pair["refresh"],
                    "scope": data.get("scope") or f"role:{user.role}",
                },
                status=status.HTTP_200_OK,
            )

        if grant_type == "client_credentials":
            client_id = data.get("client_id")
            client_secret = data.get("client_secret")
            if not client_id or not client_secret:
                raise ValidationError("client_id and client_secret are required for grant_type=client_credentials.")
            client = OAuth2Client.objects.select_related("owner").filter(client_id=client_id, is_active=True).first()
            if not client or not client.verify_secret(client_secret):
                raise AuthenticationFailed("Invalid OAuth2 client credentials.")
            if "client_credentials" not in (client.allowed_grants or []):
                raise AuthenticationFailed("Client is not authorized for client_credentials grant.")
            if not client.owner.is_active:
                raise AuthenticationFailed("Client owner account is inactive.")

            refresh = RefreshToken.for_user(client.owner)
            access = refresh.access_token
            access["role"] = client.owner.role
            access["client_id"] = client.client_id
            access["scopes"] = client.scopes
            return Response(
                {
                    "access_token": str(access),
                    "token_type": "Bearer",
                    "expires_in": expires_in,
                    "scope": " ".join(client.scopes or []),
                },
                status=status.HTTP_200_OK,
            )

        # grant_type == "refresh_token"
        raw_refresh = data.get("refresh_token")
        if not raw_refresh:
            raise ValidationError("refresh_token is required for grant_type=refresh_token.")
        try:
            old_token = RefreshToken(raw_refresh)
            user_id = old_token["user_id"]
            user = User.objects.get(pk=user_id, is_active=True)
            old_token.blacklist()
        except Exception as exc:
            raise AuthenticationFailed("Invalid or expired refresh token.") from exc

        pair = _issue_jwt_pair(user)
        return Response(
            {
                "access_token": pair["access"],
                "token_type": "Bearer",
                "expires_in": expires_in,
                "refresh_token": pair["refresh"],
                "scope": data.get("scope") or f"role:{user.role}",
            },
            status=status.HTTP_200_OK,
        )


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(tags=["Authentication"], summary="Get current authenticated user profile", responses={200: UserSerializer})
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(
        tags=["Authentication"],
        summary="Update current user profile",
        request=UserSerializer,
        responses={200: UserSerializer},
    )
    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["Authentication"],
        summary="Change current user's password",
        request=ChangePasswordSerializer,
        responses={200: {"type": "object"}},
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["old_password"]):
            raise ValidationError({"old_password": "Current password is incorrect."})
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        return Response({"message": "Password updated successfully."}, status=status.HTTP_200_OK)


@extend_schema_view(
    list=extend_schema(tags=["API Keys"], summary="List API keys"),
    retrieve=extend_schema(tags=["API Keys"], summary="Retrieve API key metadata"),
    destroy=extend_schema(tags=["API Keys"], summary="Delete an API key"),
)
class APIKeyViewSet(viewsets.ModelViewSet):
    queryset = APIKey.objects.select_related("owner")
    serializer_class = APIKeySerializer
    permission_classes = [IsLibrarianOrAdmin]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return APIKey.objects.none()
        qs = APIKey.objects.select_related("owner")
        if self.request.user.is_admin:
            return qs
        return qs.filter(owner=self.request.user)

    @extend_schema(
        tags=["API Keys"],
        summary="Generate a new scoped API key (raw key shown once)",
        request=APIKeyCreateSerializer,
        responses={201: APIKeySerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = APIKeyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance, raw_key = APIKey.generate_key(
            owner=request.user,
            name=serializer.validated_data["name"],
            scopes=serializer.validated_data.get("scopes", ["*"]),
            expires_at=serializer.validated_data.get("expires_at"),
        )
        payload = APIKeySerializer(instance).data
        payload["api_key"] = raw_key
        return Response(payload, status=status.HTTP_201_CREATED)

    @extend_schema(tags=["API Keys"], summary="Revoke an active API key", responses={200: APIKeySerializer})
    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        api_key = self.get_object()
        api_key.is_active = False
        api_key.save(update_fields=["is_active", "updated_at"])
        return Response(APIKeySerializer(api_key).data)


@extend_schema_view(
    list=extend_schema(tags=["OAuth2 Clients"], summary="List OAuth2 clients"),
    retrieve=extend_schema(tags=["OAuth2 Clients"], summary="Retrieve OAuth2 client"),
    destroy=extend_schema(tags=["OAuth2 Clients"], summary="Delete OAuth2 client"),
)
class OAuth2ClientViewSet(viewsets.ModelViewSet):
    queryset = OAuth2Client.objects.select_related("owner")
    serializer_class = OAuth2ClientSerializer
    permission_classes = [IsAdmin]
    http_method_names = ["get", "post", "delete", "head", "options"]

    @extend_schema(
        tags=["OAuth2 Clients"],
        summary="Register an OAuth2 client (client_secret shown once)",
        request=OAuth2ClientCreateSerializer,
        responses={201: OAuth2ClientSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = OAuth2ClientCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client, raw_secret = OAuth2Client.create_client(
            owner=request.user,
            name=serializer.validated_data["name"],
            allowed_grants=serializer.validated_data.get("allowed_grants"),
            scopes=serializer.validated_data.get("scopes"),
        )
        payload = OAuth2ClientSerializer(client).data
        payload["client_secret"] = raw_secret
        return Response(payload, status=status.HTTP_201_CREATED)


@extend_schema_view(
    list=extend_schema(tags=["RBAC Users"], summary="List all system users (Admin)"),
    retrieve=extend_schema(tags=["RBAC Users"], summary="Retrieve user details (Admin)"),
    create=extend_schema(tags=["RBAC Users"], summary="Create user with RBAC role (Admin)"),
    update=extend_schema(tags=["RBAC Users"], summary="Update user and role (Admin)"),
    partial_update=extend_schema(tags=["RBAC Users"], summary="Partially update user/role (Admin)"),
    destroy=extend_schema(tags=["RBAC Users"], summary="Delete user (Admin)"),
)
class UserManagementViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    permission_classes = [IsAdmin]
    filterset_fields = ["role", "is_active", "is_verified"]
    search_fields = ["email", "username", "first_name", "last_name", "reg_no"]
    ordering_fields = ["created_at", "email", "role"]

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return AdminUserWriteSerializer
        return UserSerializer
