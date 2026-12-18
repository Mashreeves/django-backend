from django.contrib import admin

from .models import Member


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ("member_code", "user", "reg_no", "member_type", "status", "verified_with_registry")
    list_filter = ("member_type", "status", "verified_with_registry")
    search_fields = ("member_code", "reg_no", "user__email", "user__first_name", "user__last_name")
