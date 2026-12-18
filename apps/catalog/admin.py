from django.contrib import admin

from .models import Author, Book, Category


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "dewey_code", "parent", "created_at")
    search_fields = ("name", "slug", "dewey_code")


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "nationality", "birth_year")
    search_fields = ("first_name", "last_name", "nationality")


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("isbn", "title", "category", "total_copies", "available_copies", "status")
    list_filter = ("status", "language", "category")
    search_fields = ("isbn", "title", "publisher")
