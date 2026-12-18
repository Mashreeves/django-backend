"""ORM Models for Architecture 2: Custom User with RBAC roles, APIKey, and OAuth2Client."""

import hashlib
import hmac
import secrets

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


class UserManager(BaseUserManager):
    """Custom manager for email-authenticated User model with RBAC roles."""

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        email = self.normalize_email(email).lower()
        if not extra_fields.get("username"):
            base_username = email.split("@")[0]
            username = base_username
            counter = 1
            while self.model.objects.filter(username=username).exists():
                username = f"{base_username}{counter}"
                counter += 1
            extra_fields["username"] = username
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra_fields):
        extra_fields.setdefault("role", User.Role.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_verified", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedUUIDModel):
    """Custom User supporting RBAC roles (admin, librarian, member, service)."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        LIBRARIAN = "librarian", "Librarian"
        MEMBER = "member", "Library Member"
        SERVICE = "service", "Service Account"

    email = models.EmailField(unique=True, db_index=True)
    username = models.CharField(max_length=150, unique=True, db_index=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER, db_index=True)
    reg_no = models.CharField(max_length=50, blank=True, null=True, unique=True, db_index=True)
    phone_number = models.CharField(max_length=25, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_staff = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta:
        db_table = "accounts_user"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["role", "is_active"], name="idx_user_role_active"),
        ]

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"

    @property
    def full_name(self) -> str:
        name = f"{self.first_name} {self.last_name}".strip()
        return name or self.username

    @property
    def is_admin(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_librarian(self) -> bool:
        return self.role == self.Role.LIBRARIAN

    @property
    def is_library_staff(self) -> bool:
        return self.is_admin or self.is_librarian


class APIKey(TimeStampedUUIDModel):
    """Scoped API Key for service-to-service and external client authentication."""

    name = models.CharField(max_length=120)
    prefix = models.CharField(max_length=16, unique=True, db_index=True)
    key_hash = models.CharField(max_length=128, unique=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_keys")
    scopes = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_api_key"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["prefix", "is_active"], name="idx_apikey_prefix_active"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix}...)"

    @staticmethod
    def hash_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @classmethod
    def generate_key(cls, owner: User, name: str, scopes=None, expires_at=None):
        raw_token = f"klib_{secrets.token_urlsafe(32)}"
        prefix = raw_token[:12]
        instance = cls.objects.create(
            owner=owner,
            name=name,
            prefix=prefix,
            key_hash=cls.hash_key(raw_token),
            scopes=scopes if scopes is not None else ["*"],
            expires_at=expires_at,
        )
        return instance, raw_token

    def verify_raw_key(self, raw_key: str) -> bool:
        return hmac.compare_digest(self.key_hash, self.hash_key(raw_key))

    def is_valid(self) -> bool:
        if not self.is_active or not self.owner.is_active:
            return False
        if self.expires_at and timezone.now() >= self.expires_at:
            return False
        return True

    def has_scope(self, required_scope: str) -> bool:
        if not self.scopes:
            return False
        if "*" in self.scopes or required_scope in self.scopes:
            return True
        namespace = required_scope.split(":")[0]
        return f"{namespace}:*" in self.scopes


class OAuth2Client(TimeStampedUUIDModel):
    """OAuth 2.0 client credentials registry supporting password & client_credentials flows."""

    name = models.CharField(max_length=120)
    client_id = models.CharField(max_length=80, unique=True, db_index=True)
    client_secret_hash = models.CharField(max_length=128)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="oauth_clients")
    allowed_grants = models.JSONField(default=list, blank=True)
    scopes = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "accounts_oauth2_client"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.client_id})"

    @staticmethod
    def hash_secret(raw_secret: str) -> str:
        return hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()

    @classmethod
    def create_client(cls, owner: User, name: str, allowed_grants=None, scopes=None):
        client_id = f"klib_cli_{secrets.token_hex(12)}"
        raw_secret = f"klib_sec_{secrets.token_urlsafe(32)}"
        instance = cls.objects.create(
            owner=owner,
            name=name,
            client_id=client_id,
            client_secret_hash=cls.hash_secret(raw_secret),
            allowed_grants=allowed_grants or ["client_credentials", "password", "refresh_token"],
            scopes=scopes or ["read", "write"],
        )
        return instance, raw_secret

    def verify_secret(self, raw_secret: str) -> bool:
        return hmac.compare_digest(self.client_secret_hash, self.hash_secret(raw_secret))
