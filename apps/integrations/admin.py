from django.contrib import admin

from .models import ExternalISBNMetadataCache, MockStudentRecord


@admin.register(MockStudentRecord)
class MockStudentRecordAdmin(admin.ModelAdmin):
    list_display = ("reg_no", "full_name", "program", "year_of_study", "enrollment_status", "is_eligible")
    list_filter = ("enrollment_status", "is_eligible", "faculty")
    search_fields = ("reg_no", "full_name", "email")


@admin.register(ExternalISBNMetadataCache)
class ExternalISBNMetadataCacheAdmin(admin.ModelAdmin):
    list_display = ("isbn", "title", "source", "publication_year", "updated_at")
    list_filter = ("source",)
    search_fields = ("isbn", "title", "publisher")
