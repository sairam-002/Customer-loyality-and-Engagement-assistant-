
import json
import uuid
from datetime import datetime, timezone

from .database import get_db_connection


def save_draft(customer_id, classification, strategy,
               offer, email, validation):

    # 1. Generate unique draft ID
    draft_id = "DRAFT-" + uuid.uuid4().hex[:12]

    # 2. Get current timestamp
    created_on = datetime.now(timezone.utc).isoformat()

    # 3. Determine review status
    if validation["checks_passed"]:
        approval_status = "PENDING"
    else:
        approval_status = "BLOCKED"

    # 4. Connect to SQLite
    conn = get_db_connection()

    try:
        conn.execute(
            """
            INSERT INTO communications (
                communication_id,
                customer_id,
                record_type,
                channel,
                message_category,
                objective,
                campaign_id,
                subject,
                body,
                primary_segment,
                all_segments_json,
                reason_codes_json,
                tone,
                created_on,
                delivery_status,
                generation_method,
                model_version,
                validation_results_json,
                approval_status,
                audit_events_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                draft_id,
                customer_id,
                "DRAFT",
                "EMAIL",
                "MARKETING",
                strategy["strategy"],
                offer["campaign_id"] if offer else None,
                email["subject"],
                email["body"],
                classification["primary_segment"],
                json.dumps(classification["segments"]),
                json.dumps(classification["reason_codes"]),
                strategy["tone"],
                created_on,
                "NOT_SENT",
                "LLM",
                email["model"],
                json.dumps(validation),
                approval_status,
                json.dumps([{
                    "action": "DRAFT_CREATED",
                    "timestamp": created_on
                }])
            )
        )

        conn.commit()

    finally:
        conn.close()

    return {
        "draft_id": draft_id,
        "approval_status": approval_status
    }


def get_draft(draft_id):

    conn = get_db_connection()

    try:
        row = conn.execute(
            """
            SELECT *
            FROM communications
            WHERE communication_id = ?
            AND record_type = 'DRAFT'
            """,
            (draft_id,)
        ).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()
