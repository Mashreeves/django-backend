"""Serializers for Architecture 2: Authentication, OAuth2, API Keys & RBAC."""

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from .models import APIKey, OAuth2Client, User


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.ReadOnlyField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "username",
            "first_name",
            "last_name",
            "full_name",
            "role",
            "reg_no",
            "phone_number",
            "is_active",
            "is_verified",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "role", "is_active", "is_verified", "created_at", "updated_at"]


class AdminUserWriteSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "username",
            "first_name",
            "last_name",
            "role",
            "reg_no",
            "phone_number",
            "is_active",
            "is_verified",
            "password",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        email = validated_data.pop("email")
        if validated_data.get("role") == User.Role.ADMIN:
            validated_data.setdefault("is_staff", True)
        return User.objects.create_user(email=email, password=password, **validated_data)

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if instance.role == User.Role.ADMIN:
            instance.is_staff = True
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = [
            "email",
            "username",
            "first_name",
            "last_name",
            "reg_no",
            "phone_number",
            "password",
            "password_confirm",
        ]
        extra_kwargs = {"username": {"required": False}}

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        confirm = attrs.pop("password_confirm", None)
        if confirm is not None and attrs["password"] != confirm:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        email = validated_data.pop("email")
        return User.objects.create_user(
            email=email,
            password=password,
            role=User.Role.MEMBER,
            **validated_data,
        )


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    token_type = serializers.CharField(default="Bearer")
    expires_in = serializers.IntegerField()


class RegisterResponseSerializer(serializers.Serializer):
    user = UserSerializer()
    tokens = TokenPairSerializer()


class LoginResponseSerializer(serializers.Serializer):
    user = UserSerializer()
    access = serializers.CharField()
    refresh = serializers.CharField()
    token_type = serializers.CharField(default="Bearer")
    expires_in = serializers.IntegerField()


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    username = serializers.CharField(required=False)
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs.get("email")
        username = attrs.get("username")
        password = attrs.get("password")

        if not email and not username:
            raise serializers.ValidationError("Provide either 'email' or 'username'.")

        user_obj = None
        if email:
            user_obj = User.objects.filter(email__iexact=email).first()
        elif username:
            user_obj = User.objects.filter(username__iexact=username).first() or User.objects.filter(
                email__iexact=username
            ).first()

        if user_obj is None:
            raise serializers.ValidationError("Invalid credentials.")

        user = authenticate(request=self.context.get("request"), email=user_obj.email, password=password)
        if user is None:
            raise serializers.ValidationError("Invalid credentials.")
        if not user.is_active:
            raise serializers.ValidationError("User account is deactivated.")

        attrs["user"] = user
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def save(self, **kwargs):
        token = RefreshToken(self.validated_data["refresh"])
        token.blacklist()


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_new_password(self, value):
        validate_password(value)
        return value


class OAuth2TokenRequestSerializer(serializers.Serializer):
    grant_type = serializers.ChoiceField(choices=["password", "client_credentials", "refresh_token"])
    username = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(required=False, allow_blank=True, write_only=True)
    client_id = serializers.CharField(required=False, allow_blank=True)
    client_secret = serializers.CharField(required=False, allow_blank=True, write_only=True)
    refresh_token = serializers.CharField(required=False, allow_blank=True)
    scope = serializers.CharField(required=False, allow_blank=True)


class OAuth2TokenResponseSerializer(serializers.Serializer):
    access_token = serializers.CharField()
    token_type = serializers.CharField(default="Bearer")
    expires_in = serializers.IntegerField()
    refresh_token = serializers.CharField(required=False, allow_null=True)
    scope = serializers.CharField(required=False, allow_blank=True)


class APIKeySerializer(serializers.ModelSerializer):
    owner_email = serializers.EmailField(source="owner.email", read_only=True)

    class Meta:
        model = APIKey
        fields = [
            "id",
            "name",
            "prefix",
            "owner",
            "owner_email",
            "scopes",
            "is_active",
            "expires_at",
            "last_used_at",
            "created_at",
        ]
        read_only_fields = ["id", "prefix", "owner", "owner_email", "last_used_at", "created_at"]


class APIKeyCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    scopes = serializers.ListField(
        child=serializers.CharField(max_length=64),
        required=False,
        default=lambda: ["*"],
    )
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


class APIKeyCreatedResponseSerializer(APIKeySerializer):
    api_key = serializers.CharField(read_only=True)

    class Meta(APIKeySerializer.Meta):
        fields = APIKeySerializer.Meta.fields + ["api_key"]


class OAuth2ClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = OAuth2Client
        fields = [
            "id",
            "name",
            "client_id",
            "owner",
            "allowed_grants",
            "scopes",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "client_id", "owner", "created_at"]


class OAuth2ClientCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    allowed_grants = serializers.ListField(
        child=serializers.ChoiceField(choices=["client_credentials", "password", "refresh_token"]),
        required=False,
        default=lambda: ["client_credentials", "password", "refresh_token"],
    )
    scopes = serializers.ListField(
        child=serializers.CharField(max_length=64),
        required=False,
        default=lambda: ["read", "write"],
    )
