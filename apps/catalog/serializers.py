"""DRF serializers for Categories, Authors, and Books."""

from rest_framework import serializers

from .models import Author, Book, Category


class CategorySerializer(serializers.ModelSerializer):
    parent_name = serializers.CharField(source="parent.name", read_only=True, default=None)
    book_count = serializers.IntegerField(source="books.count", read_only=True)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "dewey_code",
            "parent",
            "parent_name",
            "book_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class AuthorSerializer(serializers.ModelSerializer):
    full_name = serializers.ReadOnlyField()
    book_count = serializers.IntegerField(source="books.count", read_only=True)

    class Meta:
        model = Author
        fields = [
            "id",
            "first_name",
            "last_name",
            "full_name",
            "biography",
            "nationality",
            "birth_year",
            "death_year",
            "book_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class AuthorSummarySerializer(serializers.ModelSerializer):
    full_name = serializers.ReadOnlyField()

    class Meta:
        model = Author
        fields = ["id", "first_name", "last_name", "full_name"]


class CategorySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "dewey_code"]


class BookReadSerializer(serializers.ModelSerializer):
    category = CategorySummarySerializer(read_only=True)
    authors = AuthorSummarySerializer(many=True, read_only=True)
    is_available = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = [
            "id",
            "isbn",
            "title",
            "subtitle",
            "description",
            "publisher",
            "publication_year",
            "edition",
            "language",
            "page_count",
            "cover_image_url",
            "category",
            "authors",
            "total_copies",
            "available_copies",
            "is_available",
            "shelf_location",
            "status",
            "tags",
            "created_at",
            "updated_at",
        ]

    def get_is_available(self, obj: Book) -> bool:
        return obj.available_copies > 0 and obj.status == Book.Status.AVAILABLE


class BookWriteSerializer(serializers.ModelSerializer):
    author_ids = serializers.PrimaryKeyRelatedField(
        source="authors",
        queryset=Author.objects.all(),
        many=True,
        required=False,
    )
    category_id = serializers.PrimaryKeyRelatedField(
        source="category",
        queryset=Category.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Book
        fields = [
            "id",
            "isbn",
            "title",
            "subtitle",
            "description",
            "publisher",
            "publication_year",
            "edition",
            "language",
            "page_count",
            "cover_image_url",
            "category_id",
            "author_ids",
            "total_copies",
            "available_copies",
            "shelf_location",
            "status",
            "tags",
        ]
        read_only_fields = ["id"]

    def validate_isbn(self, value: str) -> str:
        normalized = Book.normalize_isbn(value)
        if len(normalized) not in (10, 13):
            raise serializers.ValidationError("ISBN must be 10 or 13 alphanumeric characters (excluding hyphens).")
        qs = Book.objects.filter(isbn=normalized)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A book with this ISBN already exists.")
        return normalized

    def validate(self, attrs):
        total = attrs.get("total_copies", getattr(self.instance, "total_copies", 1))
        available = attrs.get("available_copies")
        if available is None:
            if self.instance is None:
                attrs["available_copies"] = total
            else:
                available = self.instance.available_copies
        if available is not None and available > total:
            raise serializers.ValidationError({"available_copies": "Available copies cannot exceed total copies."})
        return attrs


class AdjustCopiesSerializer(serializers.Serializer):
    delta = serializers.IntegerField(help_text="Positive integer to add copies, negative to remove copies.")
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)
