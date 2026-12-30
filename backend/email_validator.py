
import re


def validate_email(customer, email, offer=None):

    errors = []

    # Combine subject and body
    subject = email.get("subject", "")
    body = email.get("body", "")
    text = subject + "\n" + body

    # 1. Check email content
    if not subject.strip() or not body.strip():
        errors.append("Email subject or body is empty")

    # 2. Check customer permission
    if not customer["marketing_email_consent"]:
        errors.append("Marketing consent missing")

    if customer["do_not_contact"]:
        errors.append("Customer has do-not-contact restriction")

    # 3. Check approved offer content
    if offer:
        approved_copy = offer["approved_copy"]
        terms = offer["terms"]
        expiry = offer["expires_on"]

        if approved_copy.lower() not in body.lower():
            errors.append("Approved offer wording missing or changed")

        if terms.lower() not in body.lower():
            errors.append("Approved offer terms missing or changed")

        if expiry not in body:
            errors.append("Offer expiry date missing or changed")

    # 4. Check discount percentages
    percentages = re.findall(
        r"\b(\d+(?:\.\d+)?)\s*%", text
    )

    allowed_percentages = set()

    if offer and offer["discount_type"] == "PERCENT":
        allowed_percentages.add(
            float(offer["discount_value"])
        )

    for value in percentages:
        if float(value) not in allowed_percentages:
            errors.append(f"Unsupported discount: {value}%")

    # 5. Check currency amounts
    amounts = re.findall(
        r"(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d+)?)",
        text,
        flags=re.IGNORECASE
    )

    allowed_amounts = set()

    if offer:
        # Extract approved amounts from offer text
        approved_text = offer["approved_copy"] + " " + offer["terms"]

        approved_amounts = re.findall(
            r"(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d+)?)",
            approved_text,
            flags=re.IGNORECASE
        )

        allowed_amounts.update(
            float(v.replace(",", "")) for v in approved_amounts
        )

        if offer["discount_type"] == "FIXED":
            allowed_amounts.add(float(offer["discount_value"]))

    for amount in amounts:
        value = float(amount.replace(",", ""))

        if value not in allowed_amounts:
            errors.append(f"Unsupported amount: INR {amount}")

    # 6. Check dates written in YYYY-MM-DD format
    dates = re.findall(
        r"\b\d{4}-\d{2}-\d{2}\b", text
    )

    allowed_dates = {offer["expires_on"]} if offer else set()

    for found_date in dates:
        if found_date not in allowed_dates:
            errors.append(f"Unsupported date: {found_date}")

    # 7. Check prohibited phrases
    blocked_phrases = [
        "guaranteed approval",
        "you will be penalized",
        "legal action will be taken",
        "pay immediately or else"
    ]

    for phrase in blocked_phrases:
        if phrase in text.lower():
            errors.append(f"Prohibited phrase: {phrase}")

    # 8. Determine final validation result
    if errors:
        status = "BLOCKED"
    else:
        status = "PASSED_BASIC_CHECKS"

    return {
        "status": status,
        "errors": errors,
        "checks_passed": len(errors) == 0
    }
