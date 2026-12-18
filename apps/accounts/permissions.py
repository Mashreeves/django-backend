"""Custom DRF Role-Based Access Control (RBAC) and API Key Scope permission classes."""

from rest_framework import permissions

from .models import APIKey, User


class IsAdmin(permissions.BasePermission):
    """Allows access strictly to administrators."""

    message = "Administrator privileges are required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_admin)


class IsLibrarianOrAdmin(permissions.BasePermission):
    """Allows access to librarians and administrators."""

    message = "Librarian or administrator privileges are required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_library_staff)


class IsPublicReadOrStaffWrite(permissions.BasePermission):
    """Allows unauthenticated/authenticated reads, restricts writes to library staff."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.is_library_staff)


class IsAuthenticatedReadOrStaffWrite(permissions.BasePermission):
    """Allows any authenticated user to read, restricts writes to library staff."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return user.is_library_staff


class IsOwnerOrStaff(permissions.BasePermission):
    """Object-level permission allowing resource owner or library staff."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_library_staff:
            return True
        if isinstance(obj, User):
            return obj.pk == user.pk
        if hasattr(obj, "user_id") and obj.user_id is not None:
            return obj.user_id == user.pk
        if hasattr(obj, "owner_id") and obj.owner_id is not None:
            return obj.owner_id == user.pk
        if hasattr(obj, "recipient_user_id") and obj.recipient_user_id is not None:
            return obj.recipient_user_id == user.pk
        if hasattr(obj, "member") and obj.member is not None:
            return obj.member.user_id == user.pk
        return False


class HasAPIKeyScope(permissions.BasePermission):
    """Enforces API key scope when authenticated via APIKey; JWT passes through to RBAC."""

    required_scope = None

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if isinstance(request.auth, APIKey):
            scope = getattr(view, "required_api_scope", self.required_scope)
            if scope:
                return request.auth.has_scope(scope)
        return True
