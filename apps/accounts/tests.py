"""Tests for Architecture 2: JWT, OAuth2, API Keys, and RBAC."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import APIKey, OAuth2Client, User


class AuthenticationAndRBACTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser(
            email="admin@kisii.ac.ke",
            username="admin",
            password="AdminPassword123!",
        )
        self.librarian = User.objects.create_user(
            email="librarian@kisii.ac.ke",
            username="librarian",
            password="LibPassword123!",
            role=User.Role.LIBRARIAN,
        )
        self.member = User.objects.create_user(
            email="student@kisii.ac.ke",
            username="student1",
            password="StudentPassword123!",
            role=User.Role.MEMBER,
            reg_no="IN13/00140/24",
        )

    def test_register_and_login_jwt_flow(self):
        reg_resp = self.client.post(
            "/api/v1/auth/register/",
            {
                "email": "newstudent@kisii.ac.ke",
                "username": "newstudent",
                "first_name": "Jayson",
                "last_name": "Okerosi",
                "reg_no": "IN13/00999/24",
                "password": "StrongPassword123!",
                "password_confirm": "StrongPassword123!",
            },
            format="json",
        )
        self.assertEqual(reg_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(reg_resp.data["user"]["role"], User.Role.MEMBER)
        self.assertIn("access", reg_resp.data["tokens"])

        login_resp = self.client.post(
            "/api/v1/auth/login/",
            {"email": "newstudent@kisii.ac.ke", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        access = login_resp.data["access"]
        refresh = login_resp.data["refresh"]

        # Access protected profile endpoint
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        me_resp = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(me_resp.data["email"], "newstudent@kisii.ac.ke")

        # Refresh token
        ref_resp = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(ref_resp.status_code, status.HTTP_200_OK)
        self.assertIn("access", ref_resp.data)

        # Logout (blacklist new refresh token)
        logout_resp = self.client.post(
            "/api/v1/auth/logout/",
            {"refresh": ref_resp.data["refresh"]},
            format="json",
        )
        self.assertEqual(logout_resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_oauth2_password_and_client_credentials_grants(self):
        # Password grant
        pwd_resp = self.client.post(
            "/api/v1/auth/oauth/token/",
            {
                "grant_type": "password",
                "username": "student@kisii.ac.ke",
                "password": "StudentPassword123!",
            },
            format="json",
        )
        self.assertEqual(pwd_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(pwd_resp.data["token_type"], "Bearer")
        self.assertIn("access_token", pwd_resp.data)
        self.assertIn("refresh_token", pwd_resp.data)

        # Client credentials grant
        oauth_client, raw_secret = OAuth2Client.create_client(
            owner=self.librarian,
            name="Frontend Service",
            scopes=["catalog:read", "loans:write"],
        )
        cc_resp = self.client.post(
            "/api/v1/auth/oauth/token/",
            {
                "grant_type": "client_credentials",
                "client_id": oauth_client.client_id,
                "client_secret": raw_secret,
            },
            format="json",
        )
        self.assertEqual(cc_resp.status_code, status.HTTP_200_OK)
        self.assertIn("access_token", cc_resp.data)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {cc_resp.data['access_token']}")
        me_resp = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(me_resp.data["email"], self.librarian.email)

    def test_api_key_authentication_and_revocation(self):
        # Librarian creates an API key
        self.client.force_authenticate(user=self.librarian)
        create_resp = self.client.post(
            "/api/v1/auth/api-keys/",
            {"name": "Kiosk Scanner", "scopes": ["catalog:*"]},
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        raw_key = create_resp.data["api_key"]
        key_id = create_resp.data["id"]

        # Authenticate with X-API-Key header
        anon_client = APIClient()
        me_resp = anon_client.get("/api/v1/auth/me/", HTTP_X_API_KEY=raw_key)
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(me_resp.data["email"], self.librarian.email)

        # Revoke API key
        revoke_resp = self.client.post(f"/api/v1/auth/api-keys/{key_id}/revoke/")
        self.assertEqual(revoke_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(revoke_resp.data["is_active"])

        # Revoked key is rejected with standardized error envelope
        denied_resp = anon_client.get("/api/v1/auth/me/", HTTP_X_API_KEY=raw_key)
        self.assertEqual(denied_resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("error", denied_resp.data)

    def test_expired_api_key_rejected(self):
        _, raw_key = APIKey.generate_key(
            owner=self.admin,
            name="Expired Key",
            expires_at=timezone.now() - timedelta(hours=1),
        )
        resp = self.client.get("/api/v1/auth/me/", HTTP_X_API_KEY=raw_key)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_rbac_enforcement_on_admin_endpoints(self):
        # Member cannot access /auth/users/ or /auth/api-keys/
        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.client.get("/api/v1/auth/users/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/auth/api-keys/").status_code, status.HTTP_403_FORBIDDEN)

        # Librarian cannot access /auth/users/ (Admin only)
        self.client.force_authenticate(user=self.librarian)
        self.assertEqual(self.client.get("/api/v1/auth/users/").status_code, status.HTTP_403_FORBIDDEN)

        # Admin can list and create users with roles
        self.client.force_authenticate(user=self.admin)
        list_resp = self.client.get("/api/v1/auth/users/")
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(list_resp.data["count"], 3)

    def test_postman_resilient_jwt_and_placeholder_headers(self):
        # Login to get real JWT
        login_resp = self.client.post(
            "/api/v1/auth/login/",
            {"email": self.admin.email, "password": "AdminPassword123!"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        access = login_resp.data["access"]

        # Double "Bearer Bearer <token>", lowercase "bearer", and accidentally quoted tokens all authenticate cleanly
        c = APIClient()
        me_resp = c.get("/api/v1/auth/me/", HTTP_AUTHORIZATION=f"Bearer Bearer {access}")
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(c.get("/api/v1/auth/me/", HTTP_AUTHORIZATION=f"bearer {access}").status_code, status.HTTP_200_OK)
        self.assertEqual(c.get("/api/v1/auth/me/", HTTP_AUTHORIZATION=f'Bearer "{access}"').status_code, status.HTTP_200_OK)

        # Valid JWT + unset Postman X-API-Key placeholder still authenticates via JWT
        me_resp2 = c.get(
            "/api/v1/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {access}",
            HTTP_X_API_KEY="{{apiKey}}",
        )
        self.assertEqual(me_resp2.status_code, status.HTTP_200_OK)

        # Unset Postman placeholder on protected route still strictly returns 401
        denied = c.get("/api/v1/auth/me/", HTTP_AUTHORIZATION="Bearer {{bearerToken}}")
        self.assertEqual(denied.status_code, status.HTTP_401_UNAUTHORIZED)

        # Unset Postman placeholder on public route does NOT falsely 401
        pub = c.get("/api/v1/books/", HTTP_AUTHORIZATION="Bearer {{bearerToken}}", HTTP_X_API_KEY="<API Key>")
        self.assertEqual(pub.status_code, status.HTTP_200_OK)
