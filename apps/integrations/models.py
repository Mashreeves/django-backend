"""ORM Models for configurable mocked student registry and external ISBN metadata cache."""

from django.db import models

from apps.common.models import TimeStampedUUIDModel


class MockStudentRecord(TimeStampedUUIDModel):
    """Configurable student record used by the mocked student registry verification adapter."""

    class EnrollmentStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        GRADUATED = "graduated", "Graduated"
        SUSPENDED = "suspended", "Suspended"
        DEFERRED = "deferred", "Deferred"

    reg_no = models.CharField(max_length=50, unique=True, db_index=True)
    full_name = models.CharField(max_length=200)
    email = models.EmailField(blank=True)
    phone_number = models.CharField(max_length=25, blank=True)
    faculty = models.CharField(max_length=150, blank=True)
    department = models.CharField(max_length=150, blank=True)
    program = models.CharField(max_length=150, blank=True)
    year_of_study = models.PositiveSmallIntegerField(default=1)
    enrollment_status = models.CharField(
        max_length=20,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.ACTIVE,
        db_index=True,
    )
    is_eligible = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "integrations_mock_student_record"
        ordering = ["reg_no"]
        indexes = [
            models.Index(fields=["reg_no", "enrollment_status"], name="idx_mock_student_reg_status"),
        ]

    def __str__(self) -> str:
        return f"{self.reg_no} - {self.full_name} ({self.enrollment_status})"


class ExternalISBNMetadataCache(TimeStampedUUIDModel):
    """Caches normalized book metadata retrieved from external ISBN lookup providers."""

    isbn = models.CharField(max_length=20, unique=True, db_index=True)
    source = models.CharField(max_length=50, default="openlibrary")
    title = models.CharField(max_length=255)
    subtitle = models.CharField(max_length=255, blank=True)
    authors = models.JSONField(default=list, blank=True)
    publisher = models.CharField(max_length=200, blank=True)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    language = models.CharField(max_length=50, default="English")
    description = models.TextField(blank=True)
    cover_image_url = models.URLField(blank=True)
    subjects = models.JSONField(default=list, blank=True)
    raw_payload = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "integrations_isbn_metadata_cache"
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"ISBN({self.isbn}) - {self.title}"
