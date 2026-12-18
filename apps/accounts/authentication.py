"""Custom DRF authentication classes: JWT (with Postman resilience) and API Key authentication."""

from django.utils import timezone
from rest_framework import authentication, exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import APIKey

_PLACEHOLDER_MARKERS = ("{{", "}}", "<token>", "<bearer token>", "<api key>", "<string>", "your_token_here")


def _is_unset_placeholder(value: str | None) -> bool:
    """Returns True when a client like Postman sends an empty or unexpanded template placeholder."""
    if not value:
        return True
    cleaned = value.strip()
    if not cleaned:
        return True
    lower = cleaned.lower()
    return any(marker in lower for marker in _PLACEHOLDER_MARKERS)


class LibraryJWTAuthentication(JWTAuthentication):
    """
    SimpleJWT Bearer authentication that gracefully handles common Postman mistakes:
    - Automatically strips accidental double 'Bearer Bearer <token>' prefixes.
    - Treats empty or unexpanded Postman template headers ('Bearer {{bearerToken}}')
      as unauthenticated (returning None) so public routes don't falsely 401 while
      protected routes still strictly enforce authentication.
    """

    def get_raw_token(self, header: bytes) -> bytes | None:
        parts = header.split()
        if len(parts) == 0:
            return None

        allowed_lower = {t.lower() for t in self.get_header_types()}
        if parts[0].lower() not in allowed_lower:
            return None

        # Strip accidental duplicate "Bearer Bearer <jwt>" pasted into Postman's Bearer box
        idx = 1
        while idx < len(parts) and parts[idx].lower() in allowed_lower:
            idx += 1

        if idx >= len(parts):
            return None

        # Strip accidental surrounding quotes when copying from JSON response
        token_bytes = b" ".join(parts[idx:]).strip().strip(b"\"'")
        try:
            token_str = token_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return token_bytes

        if _is_unset_placeholder(token_str):
            return None

        return token_bytes

    def get_header_types(self):
        from rest_framework_simplejwt.authentication import AUTH_HEADER_TYPE_BYTES

        return AUTH_HEADER_TYPE_BYTES


class APIKeyAuthentication(authentication.BaseAuthentication):
    """Authenticates requests via `X-API-Key` or `Authorization: Api-Key <key>`."""

    keyword = "Api-Key"

    def authenticate(self, request):
        raw_key = request.headers.get("X-API-Key")
        if not raw_key:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith(f"{self.keyword} "):
                raw_key = auth_header[len(self.keyword) + 1 :].strip()

        if _is_unset_placeholder(raw_key):
            return None

        prefix = raw_key[:12]
        try:
            api_key = APIKey.objects.select_related("owner").get(prefix=prefix)
        except APIKey.DoesNotExist as exc:
            raise exceptions.AuthenticationFailed("Invalid API key.") from exc

        if not api_key.verify_raw_key(raw_key):
            raise exceptions.AuthenticationFailed("Invalid API key.")

        if not api_key.is_valid():
            raise exceptions.AuthenticationFailed("API key is inactive or expired.")

        APIKey.objects.filter(pk=api_key.pk).update(last_used_at=timezone.now())
        request.api_key = api_key
        return (api_key.owner, api_key)

    def authenticate_header(self, request):
        return self.keyword
