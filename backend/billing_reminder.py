
from datetime import date


def generate_reminder(customer, bills, as_of=None):

    today = as_of or date.today()
    overdue_bills = []

    # Step 1: Find verified overdue invoices
    for bill in bills:

        if (
            bill["invoice_status"] != "OPEN"
            or bill["dispute_status"] != "NONE"
            or bill.get("paid_on")
            or not bill.get("invoice_verified_on")
            or not bill.get("due_on")
        ):
            continue

        due_date = date.fromisoformat(bill["due_on"])
        verified_date = date.fromisoformat(
            bill["invoice_verified_on"]
        )

        amount_due = float(bill["amount_due_inr"])
        amount_paid = float(bill.get("amount_paid_inr") or 0)
        remaining = round(amount_due - amount_paid, 2)

        if (
            due_date < today
            and verified_date <= today
            and remaining > 0
        ):
            overdue_bills.append({
                "invoice_id": bill["invoice_id"],
                "due_date": due_date,
                "amount": remaining,
                "days_overdue": (today - due_date).days
            })

    # Step 2: No eligible overdue bill
    if not overdue_bills:
        return {
            "status": "BLOCKED",
            "reason": "No verified overdue invoice"
        }

    # Step 3: Check customer contact permissions
    if (
        customer.get("do_not_contact")
        or not customer.get("transactional_email_allowed")
    ):
        return {
            "status": "BLOCKED",
            "reason": "Transactional email not permitted"
        }

    # Step 4: Choose the oldest overdue invoice
    bill = max(
        overdue_bills,
        key=lambda b: b["days_overdue"]
    )

    days = bill["days_overdue"]

    # Step 5: Select reminder stage
    if days <= 7:
        stage = 1
        tone = "gentle"
        message = (
            "This is a friendly reminder that your "
            "invoice appears to be overdue."
        )

    elif days <= 30:
        stage = 2
        tone = "polite and direct"
        message = (
            "Our records indicate that your invoice "
            "remains overdue. Please review the balance."
        )

    else:
        stage = 3
        tone = "firm but respectful"
        message = (
            "Your invoice remains overdue. Please "
            "review it and arrange payment if the "
            "balance is correct."
        )

    # Step 6: Generate email using verified facts
    subject = f"Payment reminder - {bill['invoice_id']}"

    body = f"""Hello {customer['display_name']},

{message}

Invoice ID: {bill['invoice_id']}
Outstanding amount: INR {bill['amount']:.2f}
Due date: {bill['due_date'].isoformat()}
Days overdue: {days}

If you have already paid, please disregard
this reminder.

If you believe the bill is incorrect or need
assistance, please contact your usual billing
support channel to request a review or dispute.

Regards,
Customer Billing Team
"""

    # Step 7: Return draft
    return {
        "status": "PENDING_VALIDATION",
        "stage": stage,
        "tone": tone,
        "invoice_id": bill["invoice_id"],
        "days_overdue": days,
        "subject": subject,
        "body": body
    }
