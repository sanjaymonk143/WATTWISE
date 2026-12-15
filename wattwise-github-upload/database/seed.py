"""Seed realistic demo data for WattWise."""

from __future__ import annotations

import calendar
import random
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from werkzeug.security import generate_password_hash


DEMO_USER_EMAIL = "alex@wattwise.io"
DEMO_USER_PASSWORD = "WattWiseDemo123!"


def _round4(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def seed_demo_data_for_user(conn, user_id: int, rate_per_kwh: float = 0.1650) -> None:
    """Populate realistic appliances, tariffs, and 6 months of daily usage records."""
    rng = random.Random(42 + user_id)

    with conn.cursor() as cur:
        # Ensure at least two tariffs exist for the user if none exist yet
        cur.execute("SELECT COUNT(*) FROM tariff WHERE user_id = %s", (user_id,))
        tariff_count = cur.fetchone()[0]
        if tariff_count == 0:
            cur.execute(
                """
                INSERT INTO tariff
                    (user_id, name, rate_per_kwh, fixed_monthly_charge, tax_percent, currency, is_active, effective_from)
                VALUES
                    (%s, 'Standard Residential Plan', %s, 12.50, 6.50, 'USD', TRUE, %s),
                    (%s, 'Summer Peak Saver Plan', 0.1980, 10.00, 6.50, 'USD', FALSE, %s)
                """,
                (
                    user_id,
                    Decimal(str(rate_per_kwh)),
                    date.today().replace(day=1) - timedelta(days=180),
                    user_id,
                    date.today().replace(day=1),
                ),
            )
        else:
            cur.execute(
                "SELECT rate_per_kwh FROM tariff WHERE user_id = %s AND is_active = TRUE LIMIT 1",
                (user_id,),
            )
            row = cur.fetchone()
            if row:
                rate_per_kwh = float(row[0])

        # Clear existing appliances/usage only if caller explicitly wants fresh demo seed
        cur.execute("SELECT COUNT(*) FROM appliances WHERE user_id = %s", (user_id,))
        if cur.fetchone()[0] > 0:
            return

        sample_appliances = [
            # (name, category, room, wattage, quantity, default_hours, standby_watts, efficiency, prob, min_h, max_h)
            ("Central Split Inverter AC", "HVAC", "Living Room", 1650, 1, 5.5, 4, "5-Star Inverter", 0.92, 3.0, 8.5),
            ("Smart French-Door Refrigerator", "Kitchen", "Kitchen", 180, 1, 24.0, 0, "Energy Star", 1.00, 24.0, 24.0),
            ("Electric Storage Water Heater", "Water Heating", "Master Bath", 2000, 1, 1.5, 5, "4-Star Insulated", 0.95, 0.8, 2.3),
            ("Front-Load Washer & Dryer", "Laundry", "Utility Room", 1400, 1, 1.2, 2, "A+++ Eco", 0.45, 0.9, 2.2),
            ("Induction Cooktop & Hood", "Kitchen", "Kitchen", 1800, 1, 1.3, 1, "High Efficiency", 0.88, 0.7, 2.0),
            ("Home Office Workstation", "Computing", "Study", 320, 1, 7.5, 8, "80+ Gold PSU", 0.86, 4.0, 10.0),
            ("65\" OLED Smart TV & Soundbar", "Entertainment", "Living Room", 210, 1, 3.8, 6, "Eco Mode", 0.85, 1.5, 6.0),
            ("LED Recessed Home Lighting", "Lighting", "Whole Home", 14, 16, 5.0, 0, "A+ LED", 1.00, 3.5, 7.0),
            ("Wi-Fi 6 Mesh Router & NAS", "Computing", "Study", 42, 1, 24.0, 0, "Always-On", 1.00, 24.0, 24.0),
            ("EV Level-1 Overnight Charger", "Other", "Garage", 1440, 1, 3.0, 3, "Smart Scheduled", 0.35, 2.0, 5.0),
        ]

        appliance_rows = []
        for item in sample_appliances:
            cur.execute(
                """
                INSERT INTO appliances
                    (user_id, name, category, room, wattage, quantity, default_hours_per_day,
                     standby_watts, efficiency_rating, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                RETURNING id, wattage, quantity
                """,
                (
                    user_id,
                    item[0],
                    item[1],
                    item[2],
                    item[3],
                    item[4],
                    Decimal(str(item[5])),
                    item[6],
                    item[7],
                ),
            )
            app_id, wattage, qty = cur.fetchone()
            appliance_rows.append((app_id, wattage, qty, item[8], item[9], item[10], item[1]))

        # Generate 6 months of daily logs ending today
        today = date.today()
        # Start 5 full calendar months before current month
        start_month = today.month - 5
        start_year = today.year
        while start_month <= 0:
            start_month += 12
            start_year -= 1
        start_date = date(start_year, start_month, 1)

        notes_pool = {
            "HVAC": ["Comfort cooling cycle", "Evening eco schedule", "Afternoon climate control"],
            "Kitchen": ["Daily meal prep", "Continuous refrigeration", "Standard operation"],
            "Water Heating": ["Morning & evening cycle", "Eco thermostat mode"],
            "Laundry": ["Eco 40C wash cycle", "Full family load"],
            "Computing": ["Workday session", "24/7 network uptime"],
            "Entertainment": ["Evening streaming", "Weekend movie night"],
            "Lighting": ["Evening illumination", "Dimmed ambient mode"],
            "Other": ["Off-peak top-up charge", "Scheduled overnight charge"],
        }

        records_to_insert = []
        cursor_date = start_date
        while cursor_date <= today:
            # Seasonal multiplier for realistic monthly variation
            month_offset = (today.year - cursor_date.year) * 12 + (today.month - cursor_date.month)
            seasonal = 1.0 + 0.07 * ((month_offset % 3) - 1)
            weekend_boost = 1.12 if cursor_date.weekday() >= 5 else 1.0

            for app_id, wattage, qty, prob, min_h, max_h, category in appliance_rows:
                if rng.random() > prob:
                    continue

                if min_h == 24.0 and max_h == 24.0:
                    hours = 24.0
                else:
                    base_h = rng.uniform(min_h, max_h)
                    if category in ("Entertainment", "Laundry"):
                        base_h *= weekend_boost
                    if category == "HVAC":
                        base_h *= seasonal
                    hours = round(min(24.0, max(0.25, base_h)), 2)

                kwh = (wattage * hours * qty) / 1000.0
                cost = kwh * rate_per_kwh
                note = rng.choice(notes_pool.get(category, ["Regular daily usage"]))

                records_to_insert.append(
                    (
                        user_id,
                        app_id,
                        cursor_date,
                        Decimal(str(hours)).quantize(Decimal("0.01")),
                        qty,
                        wattage,
                        _round4(kwh),
                        _round4(cost),
                        note,
                    )
                )

            cursor_date += timedelta(days=1)

        cur.executemany(
            """
            INSERT INTO usage_records
                (user_id, appliance_id, usage_date, hours_used, quantity_used,
                 wattage_snapshot, kwh_consumed, estimated_cost, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            records_to_insert,
        )


def ensure_demo_user(conn) -> int:
    """Create the demo user if it does not exist and seed sample data."""
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (DEMO_USER_EMAIL,))
        row = cur.fetchone()
        if row:
            user_id = row[0]
        else:
            cur.execute(
                """
                INSERT INTO users
                    (full_name, email, password_hash, currency, monthly_budget_kwh, monthly_budget_amount, timezone)
                VALUES (%s, %s, %s, 'USD', 620.00, 125.00, 'America/New_York')
                RETURNING id
                """,
                (
                    "Alex Mercer",
                    DEMO_USER_EMAIL,
                    generate_password_hash(DEMO_USER_PASSWORD),
                ),
            )
            user_id = cur.fetchone()[0]

    seed_demo_data_for_user(conn, user_id)
    conn.commit()
    return user_id
