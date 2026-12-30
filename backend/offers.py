
import json
from datetime import date


def get_eligible_offers(customer, campaigns, segment):

    eligible = []

    # Use the customer's data snapshot date
    today = date.fromisoformat(
        customer["profile_as_of_date"]
    )

    # Check every available campaign
    for offer in campaigns:

        # 1. Must target this customer segment
        if offer["target_segment"] != segment:
            continue

        # 2. Campaign must be approved and active
        if offer["status"] != "APPROVED":
            continue

        if not (
            date.fromisoformat(offer["starts_on"])
            <= today
            <= date.fromisoformat(offer["expires_on"])
        ):
            continue

        if date.fromisoformat(offer["approved_at"]) > today:
            continue

        # 3. Customer's plan must be eligible
        allowed_plans = offer["eligible_plan_tiers"].split("|")

        if customer["plan_tier"] not in allowed_plans:
            continue

        # 4. Customer must meet minimum requirements
        if int(customer["tenure_months"]) < int(offer["min_tenure_months"]):
            continue

        if int(customer["loyalty_points"]) < int(offer["min_loyalty_points"]):
            continue

        if int(customer["events_last_30d"]) < int(offer["min_activity_30d"]):
            continue

        # 5. Check inactivity limit (0 means no limit)
        max_inactive = int(offer["max_days_since_last_activity"])

        if max_inactive > 0:
            if int(customer["days_since_last_activity"]) > max_inactive:
                continue

        # 6. Check previous redemptions
        redemptions = json.loads(
            customer["offer_redemptions_json"] or "{}"
        )

        used = int(redemptions.get(offer["offer_id"], 0))
        limit = int(offer["max_redemptions_per_customer"])

        if used >= limit:
            continue

        # 7. Check email is an approved channel
        channels = offer["allowed_channels"].split("|")

        if "EMAIL" not in channels:
            continue

        # All checks passed!
        eligible.append({
            "campaign_id": offer["campaign_id"],
            "offer_id": offer["offer_id"],
            "title": offer["title"],
            "approved_copy": offer["approved_copy"],
            "terms": offer["terms"],
            "discount_type": offer["discount_type"],
            "discount_value": offer["discount_value"],
            "expires_on": offer["expires_on"]
        })

    return eligible
