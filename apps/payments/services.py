"""Services for M-Pesa STK Push initiation and idempotent webhook fine reconciliation."""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.circulation.models import Fine
from apps.circulation.services import record_fine_payment
from apps.common.exceptions import BusinessRuleError, ConflictError, ResourceNotFoundError

from .client import DarajaClient, normalize_kenyan_phone
from .models import MpesaTransaction


def _notify_payment_receipt_if_available(tx: MpesaTransaction):
    try:
        from apps.notifications.services import send_payment_receipt

        send_payment_receipt(tx)
    except Exception:
        pass


@transaction.atomic
def initiate_fine_stk_push(
    *,
    fine: Fine,
    phone_number: str,
    amount: Decimal | None = None,
    initiated_by=None,
    client: DarajaClient | None = None,
) -> MpesaTransaction:
    """Initiates an M-Pesa STK Push for an unpaid/partially paid Fine."""
    fine = Fine.objects.select_for_update().select_related("member").get(pk=fine.pk)
    if fine.status in (Fine.Status.PAID, Fine.Status.WAIVED):
        raise ConflictError(f"Fine is already '{fine.status}'.", code="FINE_ALREADY_SETTLED")

    payable_amount = amount if amount is not None else fine.balance_due
    if payable_amount <= Decimal("0.00"):
        raise BusinessRuleError("Payment amount must be greater than zero.", code="INVALID_PAYMENT_AMOUNT")
    if payable_amount > fine.balance_due:
        raise BusinessRuleError(
            f"Amount ({payable_amount:.2f}) exceeds remaining fine balance ({fine.balance_due:.2f}).",
            code="AMOUNT_EXCEEDS_BALANCE",
        )

    normalized_phone = normalize_kenyan_phone(phone_number)
    account_ref = f"FINE-{str(fine.id)[:8].upper()}"
    desc = f"Library fine payment for {fine.member.member_code}"

    daraja = client or DarajaClient()
    result = daraja.initiate_stk_push(
        phone_number=normalized_phone,
        amount=payable_amount,
        account_reference=account_ref,
        transaction_desc=desc,
    )
    resp_data = result["response"]
    response_code = str(resp_data.get("ResponseCode", ""))
    accepted = response_code == "0"

    tx = MpesaTransaction.objects.create(
        fine=fine,
        member=fine.member,
        initiated_by=initiated_by,
        phone_number=normalized_phone,
        amount=payable_amount,
        currency=fine.currency,
        account_reference=account_ref,
        transaction_desc=desc,
        merchant_request_id=resp_data.get("MerchantRequestID", ""),
        checkout_request_id=resp_data.get("CheckoutRequestID"),
        result_desc=resp_data.get("ResponseDescription", ""),
        status=MpesaTransaction.Status.PENDING if accepted else MpesaTransaction.Status.FAILED,
        raw_request=result["request_payload"],
    )
    return tx


def _extract_callback_metadata(stk_callback: dict) -> dict:
    items = stk_callback.get("CallbackMetadata", {}).get("Item", [])
    extracted = {}
    for item in items:
        name = item.get("Name")
        if name:
            extracted[name] = item.get("Value")
    return extracted


@transaction.atomic
def process_mpesa_callback(payload: dict) -> dict:
    """
    Processes Safaricom Daraja STK Push callback payload idempotently
    and reconciles successful payments with the linked Fine.
    """
    stk_callback = payload.get("Body", {}).get("stkCallback")
    if not stk_callback:
        raise BusinessRuleError("Malformed M-Pesa callback payload: missing Body.stkCallback.", code="INVALID_WEBHOOK_PAYLOAD")

    checkout_request_id = stk_callback.get("CheckoutRequestID")
    if not checkout_request_id:
        raise BusinessRuleError("Missing CheckoutRequestID in M-Pesa callback.", code="INVALID_WEBHOOK_PAYLOAD")

    try:
        tx = MpesaTransaction.objects.select_for_update().select_related("fine", "member").get(
            checkout_request_id=checkout_request_id
        )
    except MpesaTransaction.DoesNotExist as exc:
        raise ResourceNotFoundError(
            f"No M-Pesa transaction found for CheckoutRequestID '{checkout_request_id}'.",
            code="TRANSACTION_NOT_FOUND",
        ) from exc

    # Idempotency guard: already finalized/reconciled callbacks return cleanly without double-crediting
    if tx.reconciled or tx.status == MpesaTransaction.Status.COMPLETED:
        return {"transaction": tx, "reconciled_now": False}

    result_code = int(stk_callback.get("ResultCode", -1))
    result_desc = str(stk_callback.get("ResultDesc", ""))
    tx.result_code = result_code
    tx.result_desc = result_desc
    tx.raw_callback = payload

    if result_code == 0:
        metadata = _extract_callback_metadata(stk_callback)
        receipt = str(metadata.get("MpesaReceiptNumber", ""))
        paid_amount = Decimal(str(metadata.get("Amount", tx.amount))).quantize(Decimal("0.01"))

        tx.mpesa_receipt_number = receipt
        tx.status = MpesaTransaction.Status.COMPLETED
        tx.completed_at = timezone.now()
        tx.reconciled = True
        tx.save()

        if tx.fine.status not in (Fine.Status.PAID, Fine.Status.WAIVED):
            record_fine_payment(
                fine=tx.fine,
                amount=paid_amount,
                reference=receipt or tx.checkout_request_id,
                notes="Reconciled via M-Pesa STK Push callback",
            )
        transaction.on_commit(lambda t=tx: _notify_payment_receipt_if_available(t))
        return {"transaction": tx, "reconciled_now": True}

    if result_code == 1032:
        tx.status = MpesaTransaction.Status.CANCELLED
    else:
        tx.status = MpesaTransaction.Status.FAILED
    tx.completed_at = timezone.now()
    tx.save()
    return {"transaction": tx, "reconciled_now": False}
