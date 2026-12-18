from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import APIKey, OAuth2Client, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "username", "role", "reg_no", "is_active", "is_staff", "created_at")
    list_filter = ("role", "is_active", "is_staff", "is_verified")
    search_fields = ("email", "username", "first_name", "last_name", "reg_no")
    ordering = ("-created_at",)
    fieldsets = (
        (None, {"fields": ("email", "username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "reg_no", "phone_number")}),
        ("RBAC & Permissions", {"fields": ("role", "is_active", "is_staff", "is_superuser", "is_verified", "groups", "user_permissions")}),
    )


@admin.register(APIKey)
class APIKeyAdmin(admin.ModelAdmin):
    list_display = ("name", "prefix", "owner", "is_active", "expires_at", "last_used_at")
    list_filter = ("is_active",)
    search_fields = ("name", "prefix", "owner__email")


@admin.register(OAuth2Client)
class OAuth2ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "client_id", "owner", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "client_id", "owner__email")
