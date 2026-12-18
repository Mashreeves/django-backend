"""External ISBN metadata lookup adapter (OpenLibrary + Google Books + Mock/Cache fallback)."""

import re

import requests
from django.conf import settings
from django.db import transaction

from apps.catalog.models import Author, Book, Category
from apps.common.exceptions import BusinessRuleError, ExternalServiceError, ResourceNotFoundError

from .models import ExternalISBNMetadataCache

MOCK_ISBN_CATALOG = {
    "9780132350884": {
        "isbn": "9780132350884",
        "source": "mock_isbn_directory",
        "title": "Clean Code",
        "subtitle": "A Handbook of Agile Software Craftsmanship",
        "authors": ["Robert C. Martin"],
        "publisher": "Prentice Hall",
        "publication_year": 2008,
        "page_count": 464,
        "language": "English",
        "description": "Practical guidance for writing readable, maintainable, and testable object-oriented software.",
        "cover_image_url": "https://covers.openlibrary.org/b/isbn/9780132350884-L.jpg",
        "subjects": ["Software Engineering", "Computer Science", "Clean Code"],
    },
    "9781449373320": {
        "isbn": "9781449373320",
        "source": "mock_isbn_directory",
        "title": "Designing Data-Intensive Applications",
        "subtitle": "The Big Ideas Behind Reliable, Scalable, and Maintainable Systems",
        "authors": ["Martin Kleppmann"],
        "publisher": "O'Reilly Media",
        "publication_year": 2017,
        "page_count": 616,
        "language": "English",
        "description": "Deep dive into distributed systems, replication, partitioning, transactions, and stream processing.",
        "cover_image_url": "https://covers.openlibrary.org/b/isbn/9781449373320-L.jpg",
        "subjects": ["Databases", "Distributed Systems", "Computer Science"],
    },
    "9780262033848": {
        "isbn": "9780262033848",
        "source": "mock_isbn_directory",
        "title": "Introduction to Algorithms",
        "subtitle": "Third Edition",
        "authors": ["Thomas H. Cormen", "Charles E. Leiserson", "Ronald L. Rivest", "Clifford Stein"],
        "publisher": "MIT Press",
        "publication_year": 2009,
        "page_count": 1312,
        "language": "English",
        "description": "Comprehensive textbook covering data structures, graph algorithms, dynamic programming, and NP-completeness.",
        "cover_image_url": "https://covers.openlibrary.org/b/isbn/9780262033848-L.jpg",
        "subjects": ["Algorithms", "Data Structures", "Computer Science"],
    },
    "9781735467221": {
        "isbn": "9781735467221",
        "source": "mock_isbn_directory",
        "title": "Django for APIs",
        "subtitle": "Build web APIs with Python and Django",
        "authors": ["William S. Vincent"],
        "publisher": "WelcomeToCode",
        "publication_year": 2022,
        "page_count": 300,
        "language": "English",
        "description": "Step-by-step guide to building production REST APIs with Django REST Framework, authentication, and OpenAPI.",
        "cover_image_url": "",
        "subjects": ["Web Development", "Python", "Django"],
    },
}


def _extract_year(date_str: str | None) -> int | None:
    if not date_str:
        return None
    match = re.search(r"(19|20)\d{2}", str(date_str))
    return int(match.group(0)) if match else None


class ISBNLookupAdapter:
    """Retrieves normalized book metadata by ISBN from cache, OpenLibrary, Google Books, or mock directory."""

    def __init__(self, config: dict | None = None):
        self.config = config or settings.EXTERNAL_INTEGRATIONS
        self.mode = self.config.get("ISBN_LOOKUP_MODE", "auto").lower()
        self.timeout = int(self.config.get("ISBN_LOOKUP_TIMEOUT", 8))

    def lookup(self, raw_isbn: str, *, refresh: bool = False) -> dict:
        isbn = Book.normalize_isbn(raw_isbn)
        if len(isbn) not in (10, 13):
            raise BusinessRuleError("ISBN must be 10 or 13 characters (excluding hyphens).", code="INVALID_ISBN")

        if not refresh:
            cached = ExternalISBNMetadataCache.objects.filter(isbn=isbn).first()
            if cached:
                return self._cache_to_dict(cached, from_cache=True)

        metadata = None
        if self.mode == "mock":
            metadata = MOCK_ISBN_CATALOG.get(isbn)
        else:
            metadata = self._fetch_openlibrary(isbn) or self._fetch_google_books(isbn)
            if metadata is None and self.mode == "auto":
                metadata = MOCK_ISBN_CATALOG.get(isbn)

        if metadata is None:
            if self.mode == "live":
                raise ExternalServiceError(
                    f"Could not retrieve metadata for ISBN '{isbn}' from external providers.",
                    code="ISBN_LOOKUP_FAILED",
                )
            raise ResourceNotFoundError(f"No metadata found for ISBN '{isbn}'.", code="ISBN_NOT_FOUND")

        cached_obj, _ = ExternalISBNMetadataCache.objects.update_or_create(
            isbn=isbn,
            defaults={
                "source": metadata.get("source", "external"),
                "title": metadata["title"][:255],
                "subtitle": metadata.get("subtitle", "")[:255],
                "authors": metadata.get("authors", []),
                "publisher": metadata.get("publisher", "")[:200],
                "publication_year": metadata.get("publication_year"),
                "page_count": metadata.get("page_count"),
                "language": metadata.get("language", "English")[:50],
                "description": metadata.get("description", ""),
                "cover_image_url": metadata.get("cover_image_url", "")[:200],
                "subjects": metadata.get("subjects", []),
                "raw_payload": metadata.get("raw_payload", {}),
            },
        )
        return self._cache_to_dict(cached_obj, from_cache=False)

    def _fetch_openlibrary(self, isbn: str) -> dict | None:
        url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
        try:
            resp = requests.get(url, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
            entry = data.get(f"ISBN:{isbn}")
            if not entry:
                return None
            publishers = entry.get("publishers") or []
            return {
                "isbn": isbn,
                "source": "openlibrary",
                "title": entry.get("title", "Untitled"),
                "subtitle": entry.get("subtitle", ""),
                "authors": [a.get("name", "") for a in entry.get("authors", []) if a.get("name")],
                "publisher": publishers[0].get("name", "") if publishers else "",
                "publication_year": _extract_year(entry.get("publish_date")),
                "page_count": entry.get("number_of_pages"),
                "language": "English",
                "description": entry.get("notes", "") if isinstance(entry.get("notes"), str) else "",
                "cover_image_url": (entry.get("cover") or {}).get("large", ""),
                "subjects": [s.get("name", "") for s in entry.get("subjects", [])[:8] if s.get("name")],
                "raw_payload": entry,
            }
        except Exception:
            return None

    def _fetch_google_books(self, isbn: str) -> dict | None:
        url = f"https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn}"
        try:
            resp = requests.get(url, timeout=self.timeout)
            resp.raise_for_status()
            items = resp.json().get("items") or []
            if not items:
                return None
            info = items[0].get("volumeInfo", {})
            return {
                "isbn": isbn,
                "source": "google_books",
                "title": info.get("title", "Untitled"),
                "subtitle": info.get("subtitle", ""),
                "authors": info.get("authors", []),
                "publisher": info.get("publisher", ""),
                "publication_year": _extract_year(info.get("publishedDate")),
                "page_count": info.get("pageCount"),
                "language": info.get("language", "English"),
                "description": info.get("description", ""),
                "cover_image_url": (info.get("imageLinks") or {}).get("thumbnail", ""),
                "subjects": info.get("categories", []),
                "raw_payload": info,
            }
        except Exception:
            return None

    @staticmethod
    def _cache_to_dict(obj: ExternalISBNMetadataCache, *, from_cache: bool) -> dict:
        return {
            "isbn": obj.isbn,
            "source": obj.source,
            "from_cache": from_cache,
            "title": obj.title,
            "subtitle": obj.subtitle,
            "authors": obj.authors,
            "publisher": obj.publisher,
            "publication_year": obj.publication_year,
            "page_count": obj.page_count,
            "language": obj.language,
            "description": obj.description,
            "cover_image_url": obj.cover_image_url,
            "subjects": obj.subjects,
        }


@transaction.atomic
def import_book_by_isbn(
    raw_isbn: str,
    *,
    total_copies: int = 1,
    shelf_location: str = "",
    adapter: ISBNLookupAdapter | None = None,
) -> tuple[Book, bool]:
    """Looks up ISBN metadata and creates or updates a Catalog Book record with its Authors & Category."""
    lookup_adapter = adapter or ISBNLookupAdapter()
    meta = lookup_adapter.lookup(raw_isbn)

    category = None
    if meta.get("subjects"):
        primary_subject = meta["subjects"][0][:120]
        category, _ = Category.objects.get_or_create(name=primary_subject)

    book, created = Book.objects.get_or_create(
        isbn=meta["isbn"],
        defaults={
            "title": meta["title"],
            "subtitle": meta.get("subtitle", ""),
            "description": meta.get("description", ""),
            "publisher": meta.get("publisher", ""),
            "publication_year": meta.get("publication_year"),
            "language": meta.get("language", "English"),
            "page_count": meta.get("page_count"),
            "cover_image_url": meta.get("cover_image_url", ""),
            "category": category,
            "total_copies": total_copies,
            "available_copies": total_copies,
            "shelf_location": shelf_location,
            "tags": meta.get("subjects", []),
        },
    )

    author_objs = []
    for full_name in meta.get("authors", []):
        parts = full_name.strip().split()
        if not parts:
            continue
        first_name = " ".join(parts[:-1]) if len(parts) > 1 else parts[0]
        last_name = parts[-1] if len(parts) > 1 else ""
        author, _ = Author.objects.get_or_create(first_name=first_name, last_name=last_name)
        author_objs.append(author)
    if author_objs:
        book.authors.set(author_objs)

    return book, created
