"""DRF ViewSets for Catalog domain: Categories, Authors, and Books."""

from django.db import transaction
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsLibrarianOrAdmin, IsPublicReadOrStaffWrite
from apps.common.exceptions import BusinessRuleError

from .filters import BookFilterSet
from .models import Author, Book, Category
from .serializers import (
    AdjustCopiesSerializer,
    AuthorSerializer,
    BookReadSerializer,
    BookWriteSerializer,
    CategorySerializer,
)


@extend_schema_view(
    list=extend_schema(tags=["Catalog - Categories"], summary="List book categories"),
    retrieve=extend_schema(tags=["Catalog - Categories"], summary="Retrieve category details"),
    create=extend_schema(tags=["Catalog - Categories"], summary="Create category (Staff)"),
    update=extend_schema(tags=["Catalog - Categories"], summary="Update category (Staff)"),
    partial_update=extend_schema(tags=["Catalog - Categories"], summary="Partially update category (Staff)"),
    destroy=extend_schema(tags=["Catalog - Categories"], summary="Delete category (Staff)"),
)
class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.select_related("parent").all()
    serializer_class = CategorySerializer
    permission_classes = [IsPublicReadOrStaffWrite]
    filterset_fields = ["parent", "dewey_code"]
    search_fields = ["name", "slug", "description", "dewey_code"]
    ordering_fields = ["name", "created_at", "dewey_code"]


@extend_schema_view(
    list=extend_schema(tags=["Catalog - Authors"], summary="List authors"),
    retrieve=extend_schema(tags=["Catalog - Authors"], summary="Retrieve author details"),
    create=extend_schema(tags=["Catalog - Authors"], summary="Create author (Staff)"),
    update=extend_schema(tags=["Catalog - Authors"], summary="Update author (Staff)"),
    partial_update=extend_schema(tags=["Catalog - Authors"], summary="Partially update author (Staff)"),
    destroy=extend_schema(tags=["Catalog - Authors"], summary="Delete author (Staff)"),
)
class AuthorViewSet(viewsets.ModelViewSet):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer
    permission_classes = [IsPublicReadOrStaffWrite]
    filterset_fields = ["nationality"]
    search_fields = ["first_name", "last_name", "biography", "nationality"]
    ordering_fields = ["last_name", "first_name", "birth_year", "created_at"]


@extend_schema_view(
    list=extend_schema(tags=["Catalog - Books"], summary="List and search books"),
    retrieve=extend_schema(tags=["Catalog - Books"], summary="Retrieve book details"),
    create=extend_schema(tags=["Catalog - Books"], summary="Add book to catalog (Staff)"),
    update=extend_schema(tags=["Catalog - Books"], summary="Update book (Staff)"),
    partial_update=extend_schema(tags=["Catalog - Books"], summary="Partially update book (Staff)"),
    destroy=extend_schema(tags=["Catalog - Books"], summary="Delete book (Staff)"),
)
class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.select_related("category").prefetch_related("authors").all()
    permission_classes = [IsPublicReadOrStaffWrite]
    filterset_class = BookFilterSet
    search_fields = ["title", "subtitle", "isbn", "description", "publisher", "authors__first_name", "authors__last_name"]
    ordering_fields = ["title", "publication_year", "available_copies", "created_at"]

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return BookWriteSerializer
        return BookReadSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        book = serializer.save()
        return Response(BookReadSerializer(book).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        book = serializer.save()
        return Response(BookReadSerializer(book).data, status=status.HTTP_200_OK)

    @extend_schema(tags=["Catalog - Books"], summary="Check real-time book availability")
    @action(detail=True, methods=["get"])
    def availability(self, request, pk=None):
        book = self.get_object()
        active_loans = book.loans.filter(status__in=["active", "overdue"]).count() if hasattr(book, "loans") else 0
        pending_reservations = (
            book.reservations.filter(status__in=["pending", "ready"]).count() if hasattr(book, "reservations") else 0
        )
        return Response(
            {
                "book_id": str(book.id),
                "isbn": book.isbn,
                "title": book.title,
                "status": book.status,
                "total_copies": book.total_copies,
                "available_copies": book.available_copies,
                "is_available": book.available_copies > 0 and book.status == Book.Status.AVAILABLE,
                "active_loans": active_loans,
                "pending_reservations": pending_reservations,
            }
        )

    @extend_schema(
        tags=["Catalog - Books"],
        summary="Atomically adjust book copy inventory (Staff)",
        request=AdjustCopiesSerializer,
        responses={200: BookReadSerializer},
    )
    @action(detail=True, methods=["post"], url_path="adjust-copies", permission_classes=[IsLibrarianOrAdmin])
    def adjust_copies(self, request, pk=None):
        serializer = AdjustCopiesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delta = serializer.validated_data["delta"]

        with transaction.atomic():
            book = Book.objects.select_for_update().get(pk=pk)
            new_total = book.total_copies + delta
            new_available = book.available_copies + delta
            if new_total < 0 or new_available < 0:
                raise BusinessRuleError(
                    "Cannot reduce copies below currently checked-out inventory.",
                    code="INVALID_INVENTORY_ADJUSTMENT",
                )
            book.total_copies = new_total
            book.available_copies = new_available
            book.save()

        return Response(BookReadSerializer(book).data, status=status.HTTP_200_OK)
