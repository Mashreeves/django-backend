from django.contrib import admin

from .models import MpesaTransaction


@admin.register(MpesaTransaction)
class MpesaTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "checkout_request_id",
        "member",
        "phone_number",
        "amount",
        "mpesa_receipt_number",
        "status",
        "reconciled",
        "created_at",
    )
    list_filter = ("status", "reconciled")
    search_fields = ("checkout_request_id", "mpesa_receipt_number", "phone_number", "account_reference")
