"""DRF Views for External ISBN Lookup and Configurable Mock Student Registry Verification."""

from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLibrarianOrAdmin
from apps.catalog.serializers import BookReadSerializer

from .isbn_adapter import ISBNLookupAdapter, import_book_by_isbn
from .models import MockStudentRecord
from .serializers import (
    ISBNImportRequestSerializer,
    ISBNLookupResponseSerializer,
    MockStudentRecordSerializer,
    StudentVerificationResponseSerializer,
)
from .student_registry import StudentRegistryAdapter


class StudentRegistryVerifyView(APIView):
    """Verifies student enrollment status by registration number (supports slashes e.g. IN13/00226/24)."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["External Integrations"],
        summary="Verify student registration number against student registry",
        parameters=[
            OpenApiParameter(
                name="reg_no",
                type=str,
                location=OpenApiParameter.PATH,
                description="Kisii University registration number (e.g. IN13/00226/24 or IN13-00226-24)",
                examples=[OpenApiExample("Sample Reg No", value="IN13/00226/24")],
            ),
            OpenApiParameter(
                name="sync_member",
                type=bool,
                required=False,
                description="If true, updates matching Member.verified_with_registry when verified.",
            ),
        ],
        responses={200: StudentVerificationResponseSerializer},
    )
    def get(self, request, reg_no: str):
        sync_member = request.query_params.get("sync_member", "false").lower() in ("true", "1", "yes")
        adapter = StudentRegistryAdapter()
        result = adapter.verify(reg_no, sync_member=sync_member)
        return Response(result, status=status.HTTP_200_OK)


class RootStudentRegistryVerifyAliasView(StudentRegistryVerifyView):
    """Root-level contract alias for `/external/students/{regNo}/verify` excluded from OpenAPI duplicates."""

    @extend_schema(exclude=True)
    def get(self, request, reg_no: str):
        return super().get(request, reg_no)


class ISBNLookupView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["External Integrations"],
        summary="Lookup book metadata by ISBN (OpenLibrary / Google Books / Cache / Mock)",
        parameters=[
            OpenApiParameter(
                name="isbn",
                type=str,
                location=OpenApiParameter.PATH,
                description="ISBN-10 or ISBN-13 (e.g. 9780132350884)",
                examples=[OpenApiExample("Clean Code ISBN", value="9780132350884")],
            ),
            OpenApiParameter(
                name="refresh",
                type=bool,
                required=False,
                description="Bypass local ISBN cache and re-query provider.",
            ),
        ],
        responses={200: ISBNLookupResponseSerializer},
    )
    def get(self, request, isbn: str):
        refresh = request.query_params.get("refresh", "false").lower() in ("true", "1", "yes")
        adapter = ISBNLookupAdapter()
        data = adapter.lookup(isbn, refresh=refresh)
        return Response(data, status=status.HTTP_200_OK)


class ISBNImportBookView(APIView):
    permission_classes = [IsLibrarianOrAdmin]

    @extend_schema(
        tags=["External Integrations"],
        summary="Import a book into the catalog directly via ISBN metadata lookup (Staff)",
        request=ISBNImportRequestSerializer,
        responses={201: BookReadSerializer, 200: BookReadSerializer},
    )
    def post(self, request, isbn: str):
        serializer = ISBNImportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        book, created = import_book_by_isbn(
            isbn,
            total_copies=serializer.validated_data["total_copies"],
            shelf_location=serializer.validated_data["shelf_location"],
        )
        return Response(
            {"created": created, "book": BookReadSerializer(book).data},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@extend_schema_view(
    list=extend_schema(tags=["External Integrations"], summary="List configurable mock student records (Staff)"),
    retrieve=extend_schema(tags=["External Integrations"], summary="Retrieve mock student record (Staff)"),
    create=extend_schema(tags=["External Integrations"], summary="Create mock student record (Staff)"),
    update=extend_schema(tags=["External Integrations"], summary="Update mock student record (Staff)"),
    partial_update=extend_schema(tags=["External Integrations"], summary="Partially update mock student record (Staff)"),
    destroy=extend_schema(tags=["External Integrations"], summary="Delete mock student record (Staff)"),
)
class MockStudentRecordViewSet(viewsets.ModelViewSet):
    queryset = MockStudentRecord.objects.all()
    serializer_class = MockStudentRecordSerializer
    permission_classes = [IsLibrarianOrAdmin]
    filterset_fields = ["enrollment_status", "is_eligible", "faculty", "department"]
    search_fields = ["reg_no", "full_name", "email", "program"]
    ordering_fields = ["reg_no", "full_name", "year_of_study", "created_at"]
