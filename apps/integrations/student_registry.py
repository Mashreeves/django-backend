"""Configurable Student Registry Verification Adapter (Mock DB/Fixture & HTTP modes)."""

from datetime import datetime, timezone
from urllib.parse import unquote

import requests
from django.conf import settings
from django.db.models import Q
from django.utils import timezone as dj_timezone

from apps.common.exceptions import ExternalServiceError, ResourceNotFoundError
from apps.members.models import Member

from .models import MockStudentRecord

DEFAULT_MOCK_STUDENTS = {
    "IN13/00226/24": {
        "reg_no": "IN13/00226/24",
        "full_name": "Brian Atambo",
        "email": "brian.atambo@kisiiuniversity.ac.ke",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "program": "BSc. Computer Science",
        "year_of_study": 3,
        "enrollment_status": "active",
        "is_eligible": True,
    },
    "IN13/00140/24": {
        "reg_no": "IN13/00140/24",
        "full_name": "Jayson Okerosi",
        "email": "jayson.okerosi@kisiiuniversity.ac.ke",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "program": "BSc. Computer Science",
        "year_of_study": 3,
        "enrollment_status": "active",
        "is_eligible": True,
    },
    "IN13/00236/24": {
        "reg_no": "IN13/00236/24",
        "full_name": "Alphonce Ouma",
        "email": "alphonce.ouma@kisiiuniversity.ac.ke",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "program": "BSc. Computer Science",
        "year_of_study": 3,
        "enrollment_status": "active",
        "is_eligible": True,
    },
    "IN13/00112/24": {
        "reg_no": "IN13/00112/24",
        "full_name": "Ocholla James",
        "email": "ocholla.james@kisiiuniversity.ac.ke",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "program": "BSc. Computer Science",
        "year_of_study": 3,
        "enrollment_status": "active",
        "is_eligible": True,
    },
    "IN13/00000/19": {
        "reg_no": "IN13/00000/19",
        "full_name": "Alumni Sample Student",
        "email": "alumni@kisiiuniversity.ac.ke",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "program": "BSc. Computer Science",
        "year_of_study": 4,
        "enrollment_status": "graduated",
        "is_eligible": False,
    },
}


def normalize_reg_no(raw_reg_no: str) -> str:
    decoded = unquote(raw_reg_no).strip().upper()
    return decoded


class StudentRegistryAdapter:
    """Verifies university students against either a configurable mock registry or external HTTP service."""

    def __init__(self, config: dict | None = None):
        self.config = config or settings.EXTERNAL_INTEGRATIONS
        self.mode = self.config.get("STUDENT_REGISTRY_MODE", "mock").lower()

    def verify(self, raw_reg_no: str, *, sync_member: bool = False) -> dict:
        reg_no = normalize_reg_no(raw_reg_no)
        if self.mode == "http":
            result = self._verify_http(reg_no)
        else:
            result = self._verify_mock(reg_no)

        if sync_member and result.get("verified"):
            Member.objects.filter(reg_no__iexact=result["reg_no"]).update(
                verified_with_registry=True,
                verified_at=dj_timezone.now(),
            )
        return result

    def _verify_mock(self, reg_no: str) -> dict:
        alt_slash = reg_no.replace("-", "/")
        record = MockStudentRecord.objects.filter(
            Q(reg_no__iexact=reg_no) | Q(reg_no__iexact=alt_slash)
        ).first()

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        if record is not None:
            verified = bool(
                record.is_eligible and record.enrollment_status == MockStudentRecord.EnrollmentStatus.ACTIVE
            )
            return {
                "reg_no": record.reg_no,
                "found": True,
                "verified": verified,
                "full_name": record.full_name,
                "email": record.email,
                "phone_number": record.phone_number,
                "faculty": record.faculty,
                "department": record.department,
                "program": record.program,
                "year_of_study": record.year_of_study,
                "enrollment_status": record.enrollment_status,
                "source": "mock_registry_db",
                "verified_at": now_iso,
            }

        fixtures = {**DEFAULT_MOCK_STUDENTS, **self.config.get("MOCK_STUDENTS", {})}
        fixture = fixtures.get(reg_no) or fixtures.get(alt_slash)
        if fixture is not None:
            verified = bool(fixture.get("is_eligible", True) and fixture.get("enrollment_status") == "active")
            return {
                "reg_no": fixture["reg_no"],
                "found": True,
                "verified": verified,
                "full_name": fixture["full_name"],
                "email": fixture.get("email", ""),
                "phone_number": fixture.get("phone_number", ""),
                "faculty": fixture.get("faculty", ""),
                "department": fixture.get("department", ""),
                "program": fixture.get("program", ""),
                "year_of_study": fixture.get("year_of_study", 1),
                "enrollment_status": fixture.get("enrollment_status", "active"),
                "source": "mock_registry_fixture",
                "verified_at": now_iso,
            }

        raise ResourceNotFoundError(
            f"Student with registration number '{reg_no}' was not found in the registry.",
            code="STUDENT_NOT_FOUND",
        )

    def _verify_http(self, reg_no: str) -> dict:
        base_url = self.config.get("STUDENT_REGISTRY_URL", "").rstrip("/")
        if not base_url:
            raise ExternalServiceError(
                "STUDENT_REGISTRY_URL is not configured for HTTP verification mode.",
                code="REGISTRY_NOT_CONFIGURED",
            )
        headers = {}
        api_key = self.config.get("STUDENT_REGISTRY_API_KEY")
        if api_key:
            headers["X-API-Key"] = api_key
        url = f"{base_url}/students/{reg_no}/verify"
        try:
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code == 404:
                raise ResourceNotFoundError(
                    f"Student '{reg_no}' not found in university registry.",
                    code="STUDENT_NOT_FOUND",
                )
            resp.raise_for_status()
            data = resp.json()
            data.setdefault("source", "external_http_registry")
            return data
        except ResourceNotFoundError:
            raise
        except Exception as exc:
            raise ExternalServiceError(
                f"External student registry request failed: {exc}",
                code="STUDENT_REGISTRY_UNAVAILABLE",
            ) from exc
