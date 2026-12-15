"""End-to-end integration tests for WattWise (PostgreSQL + Flask)."""

from __future__ import annotations

import os
import re
import unittest
from datetime import date

# Point tests at the isolated test database URL if not already configured
os.environ.setdefault("DATABASE_URL", "postgresql://wattwise:wattwise@127.0.0.1:5433/wattwise")
os.environ.setdefault("AUTO_INIT_DB", "true")

from app import create_app


def extract_csrf(html_bytes: bytes) -> str:
    html = html_bytes.decode("utf-8", errors="ignore")
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    if m:
        return m.group(1)
    m2 = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
    return m2.group(1) if m2 else ""


class WattWiseEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True

    def setUp(self):
        self.client = self.app.test_client()

    def test_landing_and_health(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Watt", resp.data)
        self.assertIn(b"Slash Your Monthly Bill", resp.data)

        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["database"], "connected")

    def test_csrf_enforced(self):
        resp = self.client.post("/demo-login", data={})
        self.assertEqual(resp.status_code, 403)

    def test_demo_login_and_all_pages_render(self):
        login_page = self.client.get("/login")
        self.assertEqual(login_page.status_code, 200)
        csrf = extract_csrf(login_page.data)
        self.assertTrue(csrf)

        resp = self.client.post("/demo-login", data={"csrf_token": csrf}, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Energy Dashboard", resp.data)

        for path in ("/dashboard", "/appliances", "/usage", "/reports", "/profile", "/settings"):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, f"Failed on {path}")

        api = self.client.get("/api/dashboard/charts")
        self.assertEqual(api.status_code, 200)
        payload = api.get_json()
        self.assertIn("charts", payload)
        self.assertGreater(len(payload["charts"]["daily"]["labels"]), 27)
        self.assertEqual(len(payload["charts"]["monthly"]["labels"]), 6)

        csv_usage = self.client.get("/usage/export")
        self.assertEqual(csv_usage.status_code, 200)
        self.assertIn("text/csv", csv_usage.content_type)

        csv_rep = self.client.get("/reports/export")
        self.assertEqual(csv_rep.status_code, 200)
        self.assertIn("text/csv", csv_rep.content_type)

    def test_register_crud_calculations_and_user_isolation(self):
        # Register User A
        reg_page = self.client.get("/register")
        csrf_a = extract_csrf(reg_page.data)
        email_a = f"alice_{os.getpid()}@example.com"
        resp = self.client.post(
            "/register",
            data={
                "csrf_token": csrf_a,
                "full_name": "Alice Watt",
                "email": email_a,
                "currency": "USD",
                "password": "Password123",
                "confirm_password": "Password123",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Alice Watt", resp.data)

        # Add Appliance
        app_page = self.client.get("/appliances")
        csrf_a = extract_csrf(app_page.data)
        resp = self.client.post(
            "/appliances/add",
            data={
                "csrf_token": csrf_a,
                "name": "Test Space Heater",
                "category": "HVAC",
                "room": "Study",
                "wattage": "1500",
                "quantity": "1",
                "default_hours_per_day": "3.0",
                "standby_watts": "0",
                "efficiency_rating": "Standard",
                "is_active": "on",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Test Space Heater", resp.data)

        # Find appliance ID in usage page
        usage_page = self.client.get("/usage")
        html = usage_page.data.decode("utf-8")
        m = re.search(r'<option value="(\d+)"[^>]*>\s*Test Space Heater', html)
        self.assertIsNotNone(m)
        app_id = int(m.group(1))

        # Log Usage: 1500W * 4 hours * 1 = 6.0000 kWh
        csrf_a = extract_csrf(usage_page.data)
        today_str = date.today().isoformat()
        resp = self.client.post(
            "/usage/add",
            data={
                "csrf_token": csrf_a,
                "appliance_id": str(app_id),
                "usage_date": today_str,
                "hours_used": "4.0",
                "quantity_used": "1",
                "notes": "Cold evening",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"6.00 kWh", resp.data)

        # Verify Dashboard reflects 6.00 kWh
        dash_json = self.client.get("/api/dashboard/charts").get_json()
        self.assertAlmostEqual(dash_json["kpis"]["total_kwh"], 6.0, places=2)

        # Edit Appliance
        app_page2 = self.client.get("/appliances")
        csrf_a = extract_csrf(app_page2.data)
        resp = self.client.post(
            f"/appliances/{app_id}/edit",
            data={
                "csrf_token": csrf_a,
                "name": "Updated Space Heater",
                "category": "HVAC",
                "room": "Master Bedroom",
                "wattage": "1800",
                "quantity": "1",
                "default_hours_per_day": "2.5",
                "standby_watts": "2",
                "efficiency_rating": "Standard",
                "is_active": "on",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Updated Space Heater", resp.data)

        # Batch log day
        resp = self.client.post(
            "/usage/batch",
            data={
                "csrf_token": csrf_a,
                "usage_date": today_str,
                "appliance_ids": [str(app_id)],
                f"hours_{app_id}": "2.0",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        # 6.0 + (1800 * 2 / 1000 = 3.6) = 9.6 kWh
        dash_json_batch = self.client.get("/api/dashboard/charts").get_json()
        self.assertAlmostEqual(dash_json_batch["kpis"]["total_kwh"], 9.6, places=2)

        # Update Tariff in Settings and verify bill updates
        settings_page = self.client.get("/settings")
        csrf_a = extract_csrf(settings_page.data)
        resp = self.client.post(
            "/settings/tariff/add",
            data={
                "csrf_token": csrf_a,
                "name": "Flat 0.25 Plan",
                "rate_per_kwh": "0.25",
                "fixed_monthly_charge": "5.00",
                "tax_percent": "10",
                "currency": "USD",
                "effective_from": today_str,
                "is_active": "on",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        # 9.6 kWh * 0.25 = 2.40 + 5.00 fixed = 7.40 + 10% tax (0.74) = 8.14
        dash_json2 = self.client.get("/api/dashboard/charts").get_json()
        self.assertAlmostEqual(dash_json2["kpis"]["estimated_bill"], 8.14, places=2)

        # Update Budget & Profile & Password
        resp = self.client.post(
            "/settings/budget",
            data={
                "csrf_token": csrf_a,
                "monthly_budget_kwh": "500",
                "monthly_budget_amount": "110",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)

        resp = self.client.post(
            "/profile",
            data={
                "csrf_token": csrf_a,
                "full_name": "Alice Watt-Updated",
                "email": email_a,
                "currency": "USD",
                "timezone": "America/New_York",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Alice Watt-Updated", resp.data)

        resp = self.client.post(
            "/profile/password",
            data={
                "csrf_token": csrf_a,
                "current_password": "Password123",
                "new_password": "NewPassword456",
                "confirm_password": "NewPassword456",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"password has been updated", resp.data)

        # Logout User A and log back in with new password
        self.client.post("/logout", data={"csrf_token": csrf_a})
        login_page = self.client.get("/login")
        csrf_login = extract_csrf(login_page.data)
        relogin = self.client.post(
            "/login",
            data={"csrf_token": csrf_login, "email": email_a, "password": "NewPassword456"},
            follow_redirects=True,
        )
        self.assertEqual(relogin.status_code, 200)
        self.assertIn(b"Energy Dashboard", relogin.data)
        self.client.post("/logout", data={"csrf_token": extract_csrf(relogin.data)})

        # Register User B and verify User B cannot see or delete User A's appliance
        client_b = self.app.test_client()
        reg_b = client_b.get("/register")
        csrf_b = extract_csrf(reg_b.data)
        client_b.post(
            "/register",
            data={
                "csrf_token": csrf_b,
                "full_name": "Bob Grid",
                "email": f"bob_{os.getpid()}@example.com",
                "currency": "USD",
                "password": "Password123",
                "confirm_password": "Password123",
            },
            follow_redirects=True,
        )
        apps_b = client_b.get("/appliances")
        self.assertNotIn(b"Test Space Heater", apps_b.data)

        csrf_b = extract_csrf(apps_b.data)
        del_attempt = client_b.post(
            f"/appliances/{app_id}/delete",
            data={"csrf_token": csrf_b},
            follow_redirects=True,
        )
        self.assertIn(b"Appliance not found", del_attempt.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
