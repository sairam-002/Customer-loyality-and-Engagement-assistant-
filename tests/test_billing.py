import unittest
from datetime import date

from backend.billing import generate_reminder
from backend.main import app
from fastapi.testclient import TestClient


class BillingReminderTests(unittest.TestCase):
    def setUp(self):
        self.customer = {
            "customer_id": "C1", "display_name": "Test Customer",
            "transactional_email_allowed": 1, "do_not_contact": 0,
        }
        self.bill = {
            "invoice_id": "I1", "customer_id": "C1", "invoice_status": "OPEN",
            "dispute_status": "NONE", "due_on": "10-11-2026",
            "invoice_verified_on": "2026-11-09", "amount_due_inr": 799,
            "amount_paid_inr": None, "payment_status": None,
        }

    def reminder(self, **changes):
        return generate_reminder(
            self.customer, [dict(self.bill, **changes)], as_of=date(2026, 11, 14)
        )

    def test_verified_overdue_invoice(self):
        result = self.reminder()
        self.assertEqual(result["status"], "PENDING_REVIEW")
        self.assertEqual(result["invoices"][0]["outstanding_amount_inr"], 799)

    def test_ineligible_invoices(self):
        for changes in (
            {"invoice_status": "PAID"}, {"due_on": "14-11-2026"},
            {"due_on": "invalid"}, {"invoice_verified_on": None},
            {"dispute_status": "OPEN"}, {"amount_due_inr": "NaN"},
            {"customer_id": "OTHER"}, {"payment_status": "PENDING"},
            {"amount_paid_inr": 799},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.reminder(**changes)["status"], "NO_REMINDER")

    def test_partial_payment(self):
        result = self.reminder(
            amount_paid_inr=100, payment_status="SETTLED",
            payment_verified_on="12-11-2026",
        )
        self.assertEqual(result["invoices"][0]["outstanding_amount_inr"], 699)

    def test_contact_blocked(self):
        self.customer["do_not_contact"] = 1
        self.assertEqual(self.reminder()["status"], "BLOCKED")

    def test_local_database_endpoints(self):
        with TestClient(app) as client:
            response = client.post("/customers/CUST-00001/billing-reminder")
            self.assertEqual(response.status_code, 200)
            self.assertIn("status", response.json()["reminder"])
            self.assertEqual(client.get("/customers/CUST-00001").status_code, 200)
            self.assertEqual(
                client.post("/customers/__missing__/billing-reminder").status_code, 404
            )


if __name__ == "__main__":
    unittest.main()
