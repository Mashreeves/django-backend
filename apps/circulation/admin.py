from django.contrib import admin

from .models import Fine, Loan, Reservation


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("book", "member", "status", "borrowed_at", "due_date", "returned_at", "renewal_count")
    list_filter = ("status",)
    search_fields = ("book__title", "book__isbn", "member__member_code")


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("book", "member", "queue_position", "status", "reserved_at", "expires_at")
    list_filter = ("status",)
    search_fields = ("book__title", "member__member_code")


@admin.register(Fine)
class FineAdmin(admin.ModelAdmin):
    list_display = ("member", "loan", "amount", "paid_amount", "reason", "status", "assessed_at")
    list_filter = ("status", "reason")
    search_fields = ("member__member_code", "notes")
