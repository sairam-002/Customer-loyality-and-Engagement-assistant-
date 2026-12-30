"""Build billing reminder drafts from verified invoice records."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation


def _parse_date(value):
    if isinstance(value, date):
        return value
    for fmt in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except (TypeError, ValueError):
            pass
    return None


def generate_reminder(customer, bills, *, as_of):
    """Return a reviewable draft; this function does not send an email."""
    if not customer.get("transactional_email_allowed") or customer.get("do_not_contact"):
        return {"status": "BLOCKED", "reason": "Billing contact not permitted"}

    invoices = []
    for bill in bills:
        if bill.get("customer_id") != customer.get("customer_id"):
            continue
        if bill.get("invoice_status") not in {"OPEN", "OVERDUE", "PARTIALLY_PAID"}:
            continue
        if bill.get("dispute_status") != "NONE":
            continue
        due = _parse_date(bill.get("due_on"))
        verified = _parse_date(bill.get("invoice_verified_on"))
        if not due or not verified or due >= as_of or verified > as_of:
            continue
        try:
            amount_due = Decimal(str(bill["amount_due_inr"]))
            amount_paid = Decimal(str(bill.get("amount_paid_inr") or 0))
            if not amount_due.is_finite() or not amount_paid.is_finite():
                continue
            balance = amount_due - amount_paid
            if amount_paid < 0 or balance <= 0:
                continue
        except (KeyError, InvalidOperation, TypeError, ValueError):
            continue
        # A recorded payment must be settled and verified before drafting.
        if bill.get("payment_status") or amount_paid:
            payment_verified = _parse_date(bill.get("payment_verified_on"))
            if (bill.get("payment_status") != "SETTLED"
                    or not payment_verified or payment_verified > as_of):
                continue
        invoices.append({
            "invoice_id": bill["invoice_id"],
            "due_on": due.isoformat(),
            "outstanding_amount_inr": float(balance),
        })

    if not invoices:
        return {"status": "NO_REMINDER", "reason": "No verified overdue invoices"}

    invoices.sort(key=lambda invoice: (invoice["due_on"], invoice["invoice_id"]))
    details = "\n".join(
        f"Invoice {invoice['invoice_id']}: INR {invoice['outstanding_amount_inr']:.2f}, "
        f"due {invoice['due_on']}" for invoice in invoices
    )
    return {
        "status": "PENDING_REVIEW",
        "as_of": as_of.isoformat(),
        "subject": "Reminder about your outstanding payment",
        "body": (
            f"Hello {customer.get('display_name') or 'Customer'},\n\n"
            f"Our records show the following overdue balance:\n{details}\n\n"
            "Please review your account and arrange payment. "
            "If you have already paid or need assistance, please contact support."
        ),
        "invoices": invoices,
    }
