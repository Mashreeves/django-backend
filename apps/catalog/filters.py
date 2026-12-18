"""django-filter FilterSets for catalog querying."""

import django_filters

from .models import Book


class BookFilterSet(django_filters.FilterSet):
    category = django_filters.UUIDFilter(field_name="category_id")
    category_slug = django_filters.CharFilter(field_name="category__slug", lookup_expr="iexact")
    author = django_filters.UUIDFilter(field_name="authors__id")
    year_min = django_filters.NumberFilter(field_name="publication_year", lookup_expr="gte")
    year_max = django_filters.NumberFilter(field_name="publication_year", lookup_expr="lte")
    available_only = django_filters.BooleanFilter(method="filter_available_only")
    isbn = django_filters.CharFilter(method="filter_isbn")

    class Meta:
        model = Book
        fields = ["status", "language", "publication_year", "category", "category_slug", "author"]

    def filter_available_only(self, queryset, name, value):
        if value:
            return queryset.filter(available_copies__gt=0, status=Book.Status.AVAILABLE)
        return queryset

    def filter_isbn(self, queryset, name, value):
        return queryset.filter(isbn=Book.normalize_isbn(value))
