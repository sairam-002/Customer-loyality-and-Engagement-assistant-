
from fastapi import FastAPI, HTTPException, Query
from .database import get_db_connection
from .segmentation import classify_customer
from .strategy import select_strategy
from .offers import get_eligible_offers
from .email_generator import generate_email
from .offers import get_eligible_offers
from .strategy import select_strategy
from .email_validator import validate_email
from .billing_reminder import generate_reminder
from datetime import date
from .draft_store import save_draft, get_draft
import json
from pydantic import BaseModel
from .review import review_draft
from collections import defaultdict

app = FastAPI(
    title="Customer Loyalty and Engagement Assistant",
    description="AI-powered customer engagement MVP",
    version="1.0.0"
)


# Endpoint 1: Check whether API is running
@app.get("/")
def home():
    return {
        "message": "Customer Loyalty API is running!",
        "status": "success"
    }


# Endpoint 2: List customers
@app.get("/customers")
def get_customers(limit: int = Query(10, ge=1, le=100)):
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                customer_id,
                display_name,
                plan_tier,
                loyalty_points,
                events_last_30d
            FROM customer_profiles
            ORDER BY customer_id
            LIMIT ?
        """, (limit,))

        customers = [
            dict(row) for row in cursor.fetchall()
        ]

        return {
            "count": len(customers),
            "customers": customers
        }

    finally:
        conn.close()


# Endpoint 3: Get one customer's complete context
@app.get("/customers/{customer_id}")
def get_customer(customer_id: str):
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT *
            FROM customer_profiles
            WHERE customer_id = ?
            """,
            (customer_id,)
        )

        customer = cursor.fetchone()

        if customer is None:
            raise HTTPException(
                status_code=404,
                detail="Customer not found"
            )

        # Fetch billing history
        cursor.execute(
            """
            SELECT *
            FROM billing
            WHERE customer_id = ?
            ORDER BY due_on DESC
            """,
            (customer_id,)
        )

        billing = [
            dict(row) for row in cursor.fetchall()
        ]

        # Fetch previous communication history
        cursor.execute(
            """
            SELECT *
            FROM communications
            WHERE customer_id = ?
            ORDER BY created_on DESC
            """,
            (customer_id,)
        )

        communications = [
            dict(row) for row in cursor.fetchall()
        ]

        return {
            "customer": dict(customer),
            "billing_history": billing,
            "communication_history": communications
        }

    finally:
        conn.close()



@app.get("/customers/{customer_id}/segment")
def segment_customer(customer_id: str):

    conn = get_db_connection()

    try:
        # Fetch customer profile
        customer = conn.execute(
            """
            SELECT *
            FROM customer_profiles
            WHERE customer_id = ?
            """,
            (customer_id,)
        ).fetchone()

        if customer is None:
            raise HTTPException(
                status_code=404,
                detail="Customer not found"
            )

        # Fetch customer billing records
        invoices = conn.execute(
            """
            SELECT *
            FROM billing
            WHERE customer_id = ?
            """,
            (customer_id,)
        ).fetchall()

        # Run segmentation engine
        result = classify_customer(
            profile=dict(customer),
            invoices=[dict(row) for row in invoices]
        )

        return result

    finally:
        conn.close()



@app.get("/customers/{customer_id}/strategy")
def get_customer_strategy(customer_id: str):

    conn = get_db_connection()

    try:
        # Fetch customer details
        customer = conn.execute(
            "SELECT * FROM customer_profiles WHERE customer_id = ?",
            (customer_id,)
        ).fetchone()

        if customer is None:
            raise HTTPException(
                status_code=404,
                detail="Customer not found"
            )

        # Fetch billing history
        invoices = conn.execute(
            "SELECT * FROM billing WHERE customer_id = ?",
            (customer_id,)
        ).fetchall()

        # Classify customer
        classification = classify_customer(
            dict(customer),
            [dict(row) for row in invoices]
        )

        # Only proceed if classification succeeded
        if classification["status"] != "CLASSIFIED":
            return {
                "customer_id": customer_id,
                "classification": classification,
                "strategy": None
            }

        # Select communication strategy
        strategy = select_strategy(
            classification["primary_segment"]
        )

        return {
            "customer_id": customer_id,
            "classification": classification,
            "strategy": strategy
        }

    finally:
        conn.close()



@app.get("/customers/{customer_id}/offers")
def customer_offers(customer_id: str):

    conn = get_db_connection()

    try:
        customer = conn.execute(
            "SELECT * FROM customer_profiles WHERE customer_id = ?",
            (customer_id,)
        ).fetchone()

        if customer is None:
            raise HTTPException(404, "Customer not found")

        invoices = conn.execute(
            "SELECT * FROM billing WHERE customer_id = ?",
            (customer_id,)
        ).fetchall()

        campaigns = conn.execute(
            "SELECT * FROM campaigns"
        ).fetchall()

        # Step 1: Classify the customer
        result = classify_customer(
            dict(customer),
            [dict(row) for row in invoices]
        )

        if result["status"] != "CLASSIFIED":
            return {
                "customer_id": customer_id,
                "status": "INSUFFICIENT_DATA",
                "eligible_offers": []
            }

        # Step 2: Find matching approved offers
        offers = get_eligible_offers(
            dict(customer),
            [dict(row) for row in campaigns],
            result["primary_segment"]
        )

        return {
            "customer_id": customer_id,
            "primary_segment": result["primary_segment"],
            "eligible_offers": offers,
            "total_offers": len(offers)
        }

    finally:
        conn.close()


@app.post("/customers/{customer_id}/generate-email")
def generate_customer_email(customer_id: str):

    conn = get_db_connection()

    try:
        # 1. Fetch customer
        row = conn.execute(
            "SELECT * FROM customer_profiles WHERE customer_id = ?",
            (customer_id,)
        ).fetchone()

        if row is None:
            raise HTTPException(404, "Customer not found")

        customer = dict(row)

        # 2. Fetch billing and campaigns
        bills = [
            dict(r) for r in conn.execute(
                "SELECT * FROM billing WHERE customer_id = ?",
                (customer_id,)
            ).fetchall()
        ]

        campaigns = [
            dict(r) for r in conn.execute(
                "SELECT * FROM campaigns"
            ).fetchall()
        ]

        # 3. Classify
        classification = classify_customer(customer, bills)

        if classification["status"] != "CLASSIFIED":
            raise HTTPException(
                422, "Insufficient classification data"
            )

        segment = classification["primary_segment"]

        # For now, build only marketing email drafts
        if segment == "PAYMENT_REMINDER":
            raise HTTPException(
                422, "Billing drafts are not implemented yet"
            )

        # 4. Basic marketing permission check
        if (
            not customer["marketing_email_consent"]
            or customer["do_not_contact"]
        ):
            raise HTTPException(
                403, "Marketing contact not permitted"
            )

        # 5. Select strategy
        strategy = select_strategy(segment)

        if strategy["status"] != "STRATEGY_SELECTED":
            raise HTTPException(422, "Strategy unavailable")

        # 6. Find eligible offers
        offers = get_eligible_offers(
            customer, campaigns, segment
        )

        # Select one offer, if available
        selected_offer = offers[0] if offers else None

        # 7. Generate Gemini email
        email = generate_email(
            customer, strategy, selected_offer
        )
        # Validate the generated email
        validation = validate_email(
            customer,
            email,
            selected_offer
        )

        # Update the draft status
        if validation["status"] == "BLOCKED":
            email["status"] = "BLOCKED"
        else:
            email["status"] = "PENDING_REVIEW"

                # Save generated email in SQLite
        saved = save_draft(
            customer_id,
            classification,
            strategy,
            selected_offer,
            email,
            validation
        )


        return {
            "draft_id": saved["draft_id"],
            "customer_id": customer_id,
            "segment": segment,
            "strategy": strategy["strategy"],
            "selected_offer": selected_offer,
            "email": email,
            "validation": validation,
            "approval_status": saved["approval_status"]
        }


    finally:
        conn.close()



@app.post("/customers/{customer_id}/billing-reminder")
def create_billing_reminder(customer_id: str):

    conn = get_db_connection()

    try:
        # Get customer
        row = conn.execute(
            "SELECT * FROM customer_profiles WHERE customer_id = ?",
            (customer_id,)
        ).fetchone()

        if row is None:
            raise HTTPException(404, "Customer not found")

        customer = dict(row)

        # Get billing history
        bills = [
            dict(row) for row in conn.execute(
                "SELECT * FROM billing WHERE customer_id = ?",
                (customer_id,)
            ).fetchall()
        ]

        # Use fixed dataset demonstration date
        reminder = generate_reminder(
            customer,
            bills,
            as_of=date(2026, 11, 14)
        )

        return {
            "customer_id": customer_id,
            "reminder": reminder
        }

    finally:
        conn.close()


@app.get("/drafts/{draft_id}")
def fetch_draft(draft_id: str):

    draft = get_draft(draft_id)

    if draft is None:
        raise HTTPException(
            status_code=404,
            detail="Draft not found"
        )

    return {
        "draft_id": draft["communication_id"],
        "customer_id": draft["customer_id"],
        "subject": draft["subject"],
        "body": draft["body"],
        "segment": draft["primary_segment"],
        "approval_status": draft["approval_status"],
        "delivery_status": draft["delivery_status"],
        "validation": json.loads(
            draft["validation_results_json"] or "{}"
        )
    }



# Request structure
class ReviewRequest(BaseModel):
    action: str
    reviewer: str
    subject: str | None = None
    body: str | None = None
    feedback: str = ""


@app.post("/drafts/{draft_id}/review")
def review_email(draft_id: str, request: ReviewRequest):

    try:
        result = review_draft(
            draft_id=draft_id,
            action=request.action.upper(),
            reviewer=request.reviewer,
            subject=request.subject,
            body=request.body,
            feedback=request.feedback
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@app.get("/dashboard/customers")
def dashboard_customers():

    conn = get_db_connection()

    try:
        # Fetch all customers
        customers = conn.execute(
            "SELECT * FROM customer_profiles ORDER BY customer_id"
        ).fetchall()

        # Fetch bills in one query
        bills = conn.execute(
            "SELECT * FROM billing"
        ).fetchall()

        # Group invoices by customer
        bills_by_customer = defaultdict(list)

        for bill in bills:
            bills_by_customer[bill["customer_id"]].append(
                dict(bill)
            )

        result = []

        # Classify every customer
        for row in customers:
            customer = dict(row)
            customer_id = customer["customer_id"]

            classification = classify_customer(
                customer,
                bills_by_customer[customer_id]
            )

            result.append({
                "customer_id": customer_id,
                "name": customer["display_name"],
                "plan": customer["plan_tier"],
                "segment": (
                    classification["primary_segment"]
                    or "INSUFFICIENT_DATA"
                ),
                "loyalty_points": customer["loyalty_points"],
                "activity": customer["events_last_30d"]
            })

        return {
            "total": len(result),
            "customers": result
        }

    finally:
        conn.close()


@app.get("/dashboard/drafts")
def dashboard_drafts():

    conn = get_db_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                communication_id,
                customer_id,
                subject,
                primary_segment,
                approval_status,
                delivery_status,
                created_on

            FROM communications
            WHERE record_type = 'DRAFT'

            ORDER BY created_on DESC
            LIMIT 500
            """
        ).fetchall()

        drafts = [dict(row) for row in rows]

        return {
            "total": len(drafts),
            "drafts": drafts
        }

    finally:
        conn.close()
