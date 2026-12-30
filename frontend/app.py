
import streamlit as st
import requests
import pandas as pd

API = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="Customer Loyalty Assistant",
    page_icon="💙",
    layout="wide"
)


# ---------- API HELPER ----------

def api(method, path, data=None):
    try:
        response = requests.request(
            method,
            API + path,
            json=data,
            timeout=120
        )

        if response.ok:
            return response.json()

        st.error(
            f"API error {response.status_code}: "
            f"{response.text}"
        )

    except requests.RequestException as e:
        st.error(f"Connection error: {e}")

    return None


@st.cache_data(ttl=120)
def load_customers():
    result = api("GET", "/dashboard/customers")
    return result["customers"] if result else []


@st.cache_data(ttl=10)
def load_drafts():
    result = api("GET", "/dashboard/drafts")
    return result["drafts"] if result else []


# ---------- PERSISTENT STATE ----------

defaults = {
    "selected_customer": "CUST-00002",
    "segment_filter": "All Customers",
    "customer_search": "",
    "draft_filter": "PENDING",
    "selected_draft": None,
    "generated_emails": {},
    "billing_results": {},
    "draft_edits": {}
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def save_edit(draft_id, field, widget_key):
    """Keep unsaved edits when changing pages."""
    edits = st.session_state["draft_edits"]

    if draft_id not in edits:
        edits[draft_id] = {}

    edits[draft_id][field] = st.session_state[widget_key]


# ---------- NAVIGATION ----------

st.sidebar.title("Customer Loyalty")
st.sidebar.caption("Engagement Assistant")

page = st.sidebar.radio(
    "Navigation",
    [
        "Customers",
        "Email Studio",
        "Review Queue",
        "Billing Reminders"
    ],
    key="navigation"
)

st.title("Customer Loyalty & Engagement")
st.caption("HCLTech AI Engineer Hackathon | MVP")

customers = load_customers()

if not customers:
    st.warning("No customers available.")
    st.stop()

customer_lookup = {
    c["customer_id"]: c for c in customers
}

customer_ids = list(customer_lookup)


def customer_label(cid):
    c = customer_lookup[cid]
    return f"{c['name']} ({cid})"


# ==========================================
# PAGE 1 — CUSTOMERS
# ==========================================

if page == "Customers":

    st.header("Customer Explorer")

    df = pd.DataFrame(customers)

    a, b, c = st.columns(3)

    a.metric("Total Customers", len(df))
    b.metric("Segments", df["segment"].nunique())
    c.metric(
        "Declining Customers",
        (df["segment"] == "DECLINING_ACTIVITY").sum()
    )

    st.divider()

    col1, col2 = st.columns([1, 2])

    options = ["All Customers"] + sorted(
        df["segment"].unique().tolist()
    )

    previous_filter = st.session_state["segment_filter"]

    segment = col1.selectbox(
        "Filter by Segment",
        options,
        index=options.index(previous_filter)
        if previous_filter in options else 0
    )

    search = col2.text_input(
        "Search Customers",
        value=st.session_state["customer_search"],
        placeholder="Search name or customer ID"
    )

    st.session_state["segment_filter"] = segment
    st.session_state["customer_search"] = search

    filtered = df.copy()

    if segment != "All Customers":
        filtered = filtered[
            filtered["segment"] == segment
        ]

    if search:
        filtered = filtered[
            filtered["name"].str.contains(
                search, case=False, regex=False
            )
            |
            filtered["customer_id"].str.contains(
                search, case=False, regex=False
            )
        ]

    st.write(f"**{len(filtered)} customers found**")

    table = filtered[
        [
            "customer_id",
            "name",
            "plan",
            "segment",
            "loyalty_points"
        ]
    ].reset_index(drop=True)

    table.columns = [
        "Customer ID",
        "Customer Name",
        "Plan",
        "Segment",
        "Loyalty Points"
    ]

    event = st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        height=350,
        on_select="rerun",
        selection_mode="single-row"
    )

    if event.selection.rows:
        index = event.selection.rows[0]

        st.session_state["selected_customer"] = (
            table.iloc[index]["Customer ID"]
        )

    selected = st.session_state["selected_customer"]

    st.divider()
    st.subheader("Selected Customer")

    st.write("**Customer:**", customer_label(selected))

    customer_data = api(
        "GET", f"/customers/{selected}"
    )

    segment_data = api(
        "GET", f"/customers/{selected}/segment"
    )

    if customer_data and segment_data:

        profile = customer_data["customer"]

        a, b, c = st.columns(3)

        a.metric("Plan", profile["plan_tier"])
        b.metric("Loyalty Points", profile["loyalty_points"])
        c.metric("Recent Activity", profile["events_last_30d"])

        st.info(
            "Primary Segment: "
            + str(segment_data["primary_segment"])
        )

        with st.expander("Classification Evidence"):
            st.json(segment_data.get("evidence", {}))

        with st.expander("Billing History"):
            st.dataframe(
                pd.DataFrame(
                    customer_data["billing_history"]
                ),
                hide_index=True
            )

        st.caption(
            "Open Email Studio to generate an email "
            "for this selected customer."
        )


# ==========================================
# PAGE 2 — EMAIL STUDIO
# ==========================================

elif page == "Email Studio":

    st.header("AI Email Studio")

    current = st.session_state["selected_customer"]

    if current not in customer_ids:
        current = customer_ids[0]

    selected = st.selectbox(
        "Select Customer",
        customer_ids,
        index=customer_ids.index(current),
        format_func=customer_label
    )

    st.session_state["selected_customer"] = selected

    if st.button(
        "Generate Personalized Email",
        type="primary"
    ):

        with st.spinner("Generating email..."):

            result = api(
                "POST",
                f"/customers/{selected}/generate-email"
            )

        if result:
            st.session_state["generated_emails"][selected] = result

    # Restore previous generation for this customer
    result = st.session_state["generated_emails"].get(selected)

    if result:

        st.divider()

        st.write("**Segment:**", result["segment"])
        st.write("**Strategy:**", result["strategy"])

        email = result["email"]

        st.subheader(email["subject"])

        st.text_area(
            "Generated Email",
            email["body"],
            height=300,
            disabled=True
        )

        validation = result["validation"]

        if validation["checks_passed"]:
            st.success("Passed basic validation checks")
        else:
            st.error("Email blocked")
            st.write(validation["errors"])

        st.caption(
            "Draft saved in SQLite and available "
            "in the Review Queue."
        )


# ==========================================
# PAGE 3 — REVIEW QUEUE
# ==========================================

elif page == "Review Queue":

    st.header("Human Review Queue")

    drafts = load_drafts()

    if not drafts:
        st.info("No drafts available.")
        st.stop()

    df = pd.DataFrame(drafts)

    a, b, c = st.columns(3)

    a.metric("Total Drafts", len(df))
    b.metric(
        "Pending",
        (df["approval_status"] == "PENDING").sum()
    )
    c.metric(
        "Approved",
        (df["approval_status"] == "APPROVED").sum()
    )

    st.divider()

    statuses = [
        "All", "PENDING", "APPROVED",
        "REJECTED", "BLOCKED"
    ]

    previous = st.session_state["draft_filter"]

    filter_status = st.selectbox(
        "Filter Drafts by Status",
        statuses,
        index=statuses.index(previous)
    )

    st.session_state["draft_filter"] = filter_status

    if filter_status != "All":
        df = df[
            df["approval_status"] == filter_status
        ]

    if df.empty:
        st.info("No drafts match this filter.")
        st.stop()

    draft_records = df.to_dict("records")

    draft_lookup = {
        d["communication_id"]: d for d in draft_records
    }

    draft_ids = list(draft_lookup)

    # Remember the selected draft
    selected_id = st.session_state["selected_draft"]

    if selected_id not in draft_ids:
        selected_id = draft_ids[0]

    def draft_label(did):
        d = draft_lookup[did]
        return (
            f"{d['customer_id']} — "
            f"{d['subject'][:65]}"
        )

    selected_id = st.selectbox(
        "Select Email to Review",
        draft_ids,
        index=draft_ids.index(selected_id),
        format_func=draft_label
    )

    st.session_state["selected_draft"] = selected_id

    # Fetch selected draft
    draft = api("GET", f"/drafts/{selected_id}")

    if draft:

        st.subheader("Email Review")

        st.write("**Customer:**", draft["customer_id"])
        st.write("**Segment:**", draft["segment"])
        st.write(
            "**Approval Status:**",
            draft["approval_status"]
        )

        reviewer = st.text_input(
            "Reviewer Name",
            value="admin",
            key=f"reviewer_{selected_id}"
        )

        # Restore unsaved edits
        saved_edits = st.session_state[
            "draft_edits"
        ].get(selected_id, {})

        subject_key = f"edit_subject_{selected_id}"
        body_key = f"edit_body_{selected_id}"
        feedback_key = f"edit_feedback_{selected_id}"

        subject = st.text_input(
            "Email Subject",
            value=saved_edits.get(
                "subject", draft["subject"]
            ),
            key=subject_key,
            on_change=save_edit,
            args=(selected_id, "subject", subject_key)
        )

        body = st.text_area(
            "Email Body",
            value=saved_edits.get(
                "body", draft["body"]
            ),
            height=280,
            key=body_key,
            on_change=save_edit,
            args=(selected_id, "body", body_key)
        )

        feedback = st.text_area(
            "Reviewer Feedback",
            value=saved_edits.get("feedback", ""),
            key=feedback_key,
            on_change=save_edit,
            args=(selected_id, "feedback", feedback_key)
        )

        with st.expander("Validation Results"):
            st.json(draft["validation"])

        if draft["approval_status"] in (
            "PENDING", "BLOCKED"
        ):

            a, b, c = st.columns(3)

            action = None

            if a.button(
                "Approve",
                type="primary",
                use_container_width=True
            ):
                action = "APPROVE"

            if b.button(
                "Save Edits",
                use_container_width=True
            ):
                action = "EDIT"

            if c.button(
                "Reject",
                use_container_width=True
            ):
                action = "REJECT"

            if action:

                # The backend requires feedback for rejection
                if action == "REJECT" and not feedback.strip():
                    st.error(
                        "Please enter a rejection reason."
                    )

                elif (
                    action == "APPROVE"
                    and (
                        subject != draft["subject"]
                        or body != draft["body"]
                    )
                ):
                    st.error(
                        "You have unsaved edits. "
                        "Save Edits before approving."
                    )

                else:

                    payload = {
                        "action": action,
                        "reviewer": reviewer,
                        "feedback": feedback
                    }

                    if action == "EDIT":
                        payload["subject"] = subject
                        payload["body"] = body

                    result = api(
                        "POST",
                        f"/drafts/{selected_id}/review",
                        payload
                    )

                    if result:

                        st.session_state["last_review"] = (
                            f"{action}: "
                            f"{result['approval_status']}"
                        )

                        # Clear stale UI and cached API data
                        st.session_state["draft_edits"].pop(
                            selected_id, None
                        )

                        for key in (
                            subject_key, body_key, feedback_key
                        ):
                            st.session_state.pop(key, None)

                        load_drafts.clear()
                        st.rerun()

        else:
            st.info(
                "This draft has been finalized. "
                "Editing is disabled."
            )

    st.divider()
    st.subheader("All Matching Drafts")

    display_df = df[
        [
            "customer_id",
            "subject",
            "primary_segment",
            "approval_status"
        ]
    ].copy()

    display_df.columns = [
        "Customer",
        "Email Subject",
        "Segment",
        "Status"
    ]

    st.dataframe(
        display_df,
        hide_index=True,
        width="stretch",
        height=230
    )


# ==========================================
# PAGE 4 — BILLING REMINDERS
# ==========================================

elif page == "Billing Reminders":

    st.header("Billing Reminder Assistant")

    current = st.session_state["selected_customer"]

    if current not in customer_ids:
        current = customer_ids[0]

    selected = st.selectbox(
        "Select Customer",
        customer_ids,
        index=customer_ids.index(current),
        format_func=customer_label
    )

    st.session_state["selected_customer"] = selected

    if st.button("Generate Billing Reminder"):

        result = api(
            "POST",
            f"/customers/{selected}/billing-reminder"
        )

        if result:
            st.session_state["billing_results"][selected] = result

    # Restore previously generated reminder
    result = st.session_state["billing_results"].get(selected)

    if result:

        reminder = result["reminder"]

        st.divider()

        if reminder["status"] == "BLOCKED":
            st.error(reminder["reason"])

        else:
            a, b = st.columns(2)

            a.metric("Reminder Stage", reminder["stage"])
            b.metric("Days Overdue", reminder["days_overdue"])

            st.write("**Tone:**", reminder["tone"])
            st.subheader(reminder["subject"])

            st.text_area(
                "Reminder",
                reminder["body"],
                height=300,
                disabled=True
            )

            st.warning(
                "Preview only. Billing validation "
                "and reviewer approval are required."
            )


# ---------- NOTIFICATIONS ----------

if st.session_state.get("last_review"):
    st.toast(st.session_state.pop("last_review"))
