"""DRF Serializers for External Integrations (Student Registry & ISBN Lookup)."""

from rest_framework import serializers

from .models import MockStudentRecord


class MockStudentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = MockStudentRecord
        fields = [
            "id",
            "reg_no",
            "full_name",
            "email",
            "phone_number",
            "faculty",
            "department",
            "program",
            "year_of_study",
            "enrollment_status",
            "is_eligible",
            "metadata",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class StudentVerificationResponseSerializer(serializers.Serializer):
    reg_no = serializers.CharField()
    found = serializers.BooleanField()
    verified = serializers.BooleanField()
    full_name = serializers.CharField()
    email = serializers.EmailField(allow_blank=True)
    phone_number = serializers.CharField(allow_blank=True)
    faculty = serializers.CharField(allow_blank=True)
    department = serializers.CharField(allow_blank=True)
    program = serializers.CharField(allow_blank=True)
    year_of_study = serializers.IntegerField()
    enrollment_status = serializers.CharField()
    source = serializers.CharField()
    verified_at = serializers.DateTimeField()


class ISBNLookupResponseSerializer(serializers.Serializer):
    isbn = serializers.CharField()
    source = serializers.CharField()
    from_cache = serializers.BooleanField()
    title = serializers.CharField()
    subtitle = serializers.CharField(allow_blank=True)
    authors = serializers.ListField(child=serializers.CharField())
    publisher = serializers.CharField(allow_blank=True)
    publication_year = serializers.IntegerField(allow_null=True)
    page_count = serializers.IntegerField(allow_null=True)
    language = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    cover_image_url = serializers.CharField(allow_blank=True)
    subjects = serializers.ListField(child=serializers.CharField())


class ISBNImportRequestSerializer(serializers.Serializer):
    total_copies = serializers.IntegerField(min_value=1, max_value=500, default=1)
    shelf_location = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
