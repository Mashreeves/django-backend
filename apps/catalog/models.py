"""ORM Models for Library Catalog: Category, Author, and Book with indexes and constraints."""

from django.db import models
from django.db.models import F, Q
from django.utils.text import slugify

from apps.common.models import TimeStampedUUIDModel


class Category(TimeStampedUUIDModel):
    """Hierarchical book category / subject classification."""

    name = models.CharField(max_length=120, unique=True, db_index=True)
    slug = models.SlugField(max_length=140, unique=True, db_index=True, blank=True)
    description = models.TextField(blank=True)
    dewey_code = models.CharField(max_length=32, blank=True, db_index=True)
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subcategories",
    )

    class Meta:
        db_table = "catalog_category"
        verbose_name_plural = "Categories"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or "category"
            slug = base_slug
            counter = 1
            while Category.objects.exclude(pk=self.pk).filter(slug=slug).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)


class Author(TimeStampedUUIDModel):
    """Book author record."""

    first_name = models.CharField(max_length=100, db_index=True)
    last_name = models.CharField(max_length=100, db_index=True)
    biography = models.TextField(blank=True)
    nationality = models.CharField(max_length=100, blank=True)
    birth_year = models.PositiveSmallIntegerField(null=True, blank=True)
    death_year = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = "catalog_author"
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["last_name", "first_name"], name="idx_author_full_name"),
        ]

    def __str__(self) -> str:
        return self.full_name

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class Book(TimeStampedUUIDModel):
    """Core catalog book entity with copy inventory and availability constraints."""

    class Status(models.TextChoices):
        AVAILABLE = "available", "Available"
        CHECKED_OUT = "checked_out", "Checked Out"
        RESERVED = "reserved", "Reserved"
        MAINTENANCE = "maintenance", "Maintenance"
        ARCHIVED = "archived", "Archived"

    isbn = models.CharField(max_length=20, unique=True, db_index=True)
    title = models.CharField(max_length=255, db_index=True)
    subtitle = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    publisher = models.CharField(max_length=200, blank=True)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)
    edition = models.CharField(max_length=50, blank=True)
    language = models.CharField(max_length=50, default="English", db_index=True)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    cover_image_url = models.URLField(blank=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="books",
    )
    authors = models.ManyToManyField(Author, related_name="books", blank=True)
    total_copies = models.PositiveIntegerField(default=1)
    available_copies = models.PositiveIntegerField(default=1)
    shelf_location = models.CharField(max_length=64, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE, db_index=True)
    tags = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "catalog_book"
        ordering = ["title"]
        indexes = [
            models.Index(fields=["title", "status"], name="idx_book_title_status"),
            models.Index(fields=["category", "status"], name="idx_book_category_status"),
            models.Index(fields=["publication_year", "language"], name="idx_book_year_lang"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(available_copies__lte=F("total_copies")),
                name="chk_book_available_lte_total",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.isbn})"

    @staticmethod
    def normalize_isbn(raw_isbn: str) -> str:
        return "".join(ch for ch in raw_isbn.strip().upper() if ch.isalnum())

    def sync_status(self):
        if self.status in (self.Status.ARCHIVED, self.Status.MAINTENANCE):
            return
        if self.available_copies > 0:
            self.status = self.Status.AVAILABLE
        else:
            self.status = self.Status.CHECKED_OUT

    def save(self, *args, **kwargs):
        if self.isbn:
            self.isbn = self.normalize_isbn(self.isbn)
        self.sync_status()
        super().save(*args, **kwargs)
