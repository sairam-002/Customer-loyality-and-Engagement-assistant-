
import json
from datetime import datetime, timezone

from .database import get_db_connection
from .email_validator import validate_email
from .offers import get_eligible_offers


def review_draft(draft_id, action, reviewer,
                 subject=None, body=None, feedback=""):

    conn = get_db_connection()

    try:
        # Step 1: Fetch saved draft
        row = conn.execute(
            """
            SELECT * FROM communications
            WHERE communication_id = ?
            AND record_type = 'DRAFT'
            """,
            (draft_id,)
        ).fetchone()

        if row is None:
            raise ValueError("Draft not found")

        draft = dict(row)

        # Step 2: Allow only marketing drafts for now
        if draft["message_category"] != "MARKETING":
            raise ValueError("Billing review is not ready yet")

        if draft["approval_status"] not in ("PENDING", "BLOCKED"):
            raise ValueError("Draft is already finalized")

        # Step 3: Get customer and campaign data
        customer = dict(conn.execute(
            "SELECT * FROM customer_profiles WHERE customer_id = ?",
            (draft["customer_id"],)
        ).fetchone())

        campaigns = [
            dict(row) for row in conn.execute(
                "SELECT * FROM campaigns"
            ).fetchall()
        ]

        # Find currently eligible offers
        eligible = get_eligible_offers(
            customer, campaigns, draft["primary_segment"]
        )

        offer = None

        if draft["campaign_id"]:
            offer = next(
                (o for o in eligible
                 if o["campaign_id"] == draft["campaign_id"]),
                None
            )

            if offer is None:
                raise ValueError("Saved offer is no longer eligible")

        # Step 4: Handle the reviewer action
        new_subject = draft["subject"]
        new_body = draft["body"]
        status = draft["approval_status"]
        validation = json.loads(
            draft["validation_results_json"] or "{}"
        )

        if action == "EDIT":
            if not subject or not body:
                raise ValueError("Subject and body are required")

            new_subject = subject
            new_body = body

        elif action == "REJECT":
            if not feedback.strip():
                raise ValueError("Rejection feedback is required")

            status = "REJECTED"

        elif action != "APPROVE":
            raise ValueError("Invalid action")

        # Step 5: Revalidate before edit/approval
        if action in ("EDIT", "APPROVE"):

            validation = validate_email(
                customer,
                {"subject": new_subject, "body": new_body},
                offer
            )

            if validation["checks_passed"]:
                status = (
                    "APPROVED" if action == "APPROVE"
                    else "PENDING"
                )
            else:
                status = "BLOCKED"

        # Step 6: Record the review event
        timestamp = datetime.now(timezone.utc).isoformat()

        audit = json.loads(draft["audit_events_json"] or "[]")

        audit.append({
            "action": action,
            "reviewer": reviewer,
            "timestamp": timestamp,
            "result": status,
            "feedback": feedback
        })

        # Step 7: Update SQLite
        conn.execute(
            """
            UPDATE communications
            SET subject = ?,
                body = ?,
                approval_status = ?,
                validation_results_json = ?,
                reviewer_id = ?,
                reviewer_feedback = ?,
                reviewed_on = ?,
                audit_events_json = ?
            WHERE communication_id = ?
            """,
            (
                new_subject,
                new_body,
                status,
                json.dumps(validation),
                reviewer,
                feedback,
                timestamp,
                json.dumps(audit),
                draft_id
            )
        )

        conn.commit()

        return {
            "draft_id": draft_id,
            "action": action,
            "approval_status": status,
            "reviewer": reviewer,
            "validation": validation
        }

    finally:
        conn.close()
