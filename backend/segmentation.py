
import json
from datetime import date
from pathlib import Path

# Load our existing segmentation policy
BASE_DIR = Path(__file__).resolve().parent.parent
POLICY_PATH = BASE_DIR / "config" / "segments.json"


def classify_customer(
    profile: dict,
    invoices: list[dict],
    as_of: date | None = None
):
    policy = json.loads(
        POLICY_PATH.read_text(encoding="utf-8")
    )

    rules = policy["definitions"]
    today = as_of or date.today()

    # Step 1: Validate required customer information
    required = [
        "tenure_months",
        "loyalty_points",
        "events_last_30d",
        "events_previous_30d",
        "days_since_last_activity",
        "ontime_payment_rate",
    ]

    missing = [
        col for col in required
        if profile.get(col) is None
    ]

    completeness = round(
        (len(required) - len(missing)) / len(required), 2
    )

    if missing:
        return {
            "customer_id": profile["customer_id"],
            "status": "INSUFFICIENT_DATA",
            "primary_segment": None,
            "segments": [],
            "reason_codes": [
                "MISSING_" + col.upper() for col in missing
            ],
            "confidence_score": completeness,
            "confidence_note": policy["confidence_note"],
        }

    # Step 2: Extract customer metrics
    current = int(profile["events_last_30d"])
    previous = int(profile["events_previous_30d"])
    inactive_days = int(profile["days_since_last_activity"])
    tenure = int(profile["tenure_months"])
    points = int(profile["loyalty_points"])
    on_time_rate = float(profile["ontime_payment_rate"])

    if previous > 0:
        activity_ratio = current / previous
    else:
        activity_ratio = 1.0 if current > 0 else 0.0

    # Step 3: Find verified overdue bills
    overdue = []

    for invoice in invoices:
        verified_on = invoice.get("invoice_verified_on")
        due_on = invoice.get("due_on")

        if not verified_on or not due_on:
            continue

        if (
            invoice["invoice_status"] == "OPEN"
            and invoice["dispute_status"] == "NONE"
            and not invoice.get("paid_on")
            and date.fromisoformat(verified_on) <= today
            and date.fromisoformat(due_on) < today
            and float(invoice["amount_due_inr"]) > 0
        ):
            overdue.append({
                "invoice_id": invoice["invoice_id"],
                "days_overdue": (
                    today - date.fromisoformat(due_on)
                ).days,
                "amount_due_inr": float(
                    invoice["amount_due_inr"]
                ),
            })

    # Step 4: Apply segmentation rules
    segments = []
    reasons = []

    def mark(segment, reason):
        segments.append(segment)
        reasons.append(reason)

    # Payment reminder
    if overdue:
        mark(
            "PAYMENT_REMINDER",
            "VERIFIED_UNPAID_OVERDUE_INVOICE"
        )

    # Dormant customer
    if inactive_days >= rules["DORMANT"][
        "min_days_since_last_activity"
    ]:
        mark("DORMANT", "INACTIVE_45_PLUS_DAYS")

    # Declining activity
    declining = rules["DECLINING_ACTIVITY"]

    if (
        previous >= declining["min_events_previous_30d"]
        and current >= declining["min_events_30d"]
        and activity_ratio <= declining["max_activity_ratio"]
    ):
        mark("DECLINING_ACTIVITY", "ACTIVITY_DECLINED")

    # Loyalty candidate
    loyalty = rules["LOYALTY_CANDIDATE"]

    if (
        tenure >= loyalty["min_tenure_months"]
        and points >= loyalty["min_points"]
        and current >= loyalty["min_events_30d"]
        and on_time_rate >= loyalty["min_on_time_rate"]
        and not overdue
    ):
        mark("LOYALTY_CANDIDATE", "LOYALTY_THRESHOLDS_MET")

    # Consistent customer
    consistent = rules["CONSISTENT"]

    if (
        current >= consistent["min_events_30d"]
        and activity_ratio >= consistent["min_activity_ratio"]
        and on_time_rate >= consistent["min_on_time_rate"]
        and not overdue
    ):
        mark(
            "CONSISTENT",
            "CONSISTENT_ACTIVITY_AND_PAYMENTS"
        )

    # Fallback if no activity segment matched
    activity_segments = {
        "DORMANT",
        "DECLINING_ACTIVITY",
        "LOYALTY_CANDIDATE",
        "CONSISTENT",
    }

    if not activity_segments.intersection(segments):
        mark("LOW_ENGAGEMENT", "NO_OTHER_ACTIVITY_SEGMENT")

    # Step 5: Determine primary segment
    primary = next(
        segment
        for segment in policy["primary_priority"]
        if segment in segments
    )

    # Step 6: Return classification with evidence
    return {
        "customer_id": profile["customer_id"],
        "status": "CLASSIFIED",
        "primary_segment": primary,
        "segments": segments,
        "reason_codes": reasons,
        "confidence_score": completeness,
        "confidence_note": policy["confidence_note"],
        "evidence": {
            "events_last_30d": current,
            "events_previous_30d": previous,
            "activity_ratio": round(activity_ratio, 3),
            "days_since_last_activity": inactive_days,
            "tenure_months": tenure,
            "loyalty_points": points,
            "ontime_payment_rate": on_time_rate,
            "verified_overdue_invoices": overdue,
            "activity_snapshot_date": profile.get(
                "profile_as_of_date"
            ),
            "billing_checked_as_of": today.isoformat(),
        },
        "policy_version": policy["policy_version"],
    }
