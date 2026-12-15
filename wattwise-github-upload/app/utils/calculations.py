"""Calculation utilities for WattWise electricity and billing metrics."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

CURRENCY_SYMBOLS: dict[str, str] = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "INR": "₹",
    "CAD": "C$",
    "AUD": "A$",
    "JPY": "¥",
}

APPLIANCE_CATEGORIES = [
    "HVAC",
    "Kitchen",
    "Water Heating",
    "Laundry",
    "Computing",
    "Entertainment",
    "Lighting",
    "Other",
]

EFFICIENCY_RATINGS = [
    "5-Star Inverter",
    "Energy Star",
    "A+++ Eco",
    "High Efficiency",
    "Standard",
    "Always-On",
]


def currency_symbol(code: str | None) -> str:
    return CURRENCY_SYMBOLS.get((code or "USD").upper(), "$")


def calculate_kwh(wattage: int | float, hours_used: int | float, quantity: int = 1) -> Decimal:
    """Compute kWh = (Wattage (W) * Hours * Quantity) / 1000."""
    kwh = (Decimal(str(wattage)) * Decimal(str(hours_used)) * Decimal(str(quantity))) / Decimal("1000")
    return kwh.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def calculate_bill(total_kwh: float | Decimal, tariff: dict[str, Any] | None, currency_fallback: str = "USD") -> dict[str, Any]:
    """Compute detailed electricity bill breakdown from total kWh and active tariff."""
    kwh = float(total_kwh or 0.0)
    if tariff:
        rate = float(tariff["rate_per_kwh"])
        fixed = float(tariff["fixed_monthly_charge"])
        tax_pct = float(tariff["tax_percent"])
        curr = tariff.get("currency") or currency_fallback
        tariff_name = tariff["name"]
    else:
        rate = 0.16
        fixed = 0.0
        tax_pct = 0.0
        curr = currency_fallback
        tariff_name = "Default Flat Rate"

    energy_charge = round(kwh * rate, 2)
    fixed_charge = round(fixed if kwh > 0 else 0.0, 2)
    subtotal = round(energy_charge + fixed_charge, 2)
    tax_amount = round(subtotal * (tax_pct / 100.0), 2)
    total_bill = round(subtotal + tax_amount, 2)

    return {
        "total_kwh": round(kwh, 2),
        "rate_per_kwh": round(rate, 4),
        "energy_charge": energy_charge,
        "fixed_charge": fixed_charge,
        "subtotal": subtotal,
        "tax_percent": round(tax_pct, 2),
        "tax_amount": tax_amount,
        "total_bill": total_bill,
        "currency": curr,
        "symbol": currency_symbol(curr),
        "tariff_name": tariff_name,
    }


def parse_month_param(month_str: str | None) -> tuple[int, int, date, date]:
    """Parse YYYY-MM string into (year, month, first_day, last_day). Defaults to current month."""
    today = date.today()
    year, month = today.year, today.month
    if month_str and "-" in month_str:
        parts = month_str.split("-", 1)
        try:
            y = int(parts[0])
            m = int(parts[1])
            if 2000 <= y <= 2100 and 1 <= m <= 12:
                year, month = y, m
        except ValueError:
            pass
    last_day_num = calendar.monthrange(year, month)[1]
    return year, month, date(year, month, 1), date(year, month, last_day_num)


def previous_month(year: int, month: int) -> tuple[int, int, date, date]:
    """Return (year, month, first_day, last_day) for the prior calendar month."""
    if month == 1:
        py, pm = year - 1, 12
    else:
        py, pm = year, month - 1
    last_day_num = calendar.monthrange(py, pm)[1]
    return py, pm, date(py, pm, 1), date(py, pm, last_day_num)


def get_active_tariff(fetch_one_fn, user_id: int) -> dict[str, Any] | None:
    """Return the user's active tariff plan, or latest tariff if none flagged active."""
    tariff = fetch_one_fn(
        "SELECT * FROM tariff WHERE user_id = %s AND is_active = TRUE LIMIT 1",
        (user_id,),
    )
    if not tariff:
        tariff = fetch_one_fn(
            "SELECT * FROM tariff WHERE user_id = %s ORDER BY id DESC LIMIT 1",
            (user_id,),
        )
    return tariff


def sync_current_month_record_costs(conn, user_id: int, rate_per_kwh: float) -> None:
    """Update estimated_cost on current month usage records when active tariff changes."""
    first_of_month = date.today().replace(day=1)
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE usage_records
            SET estimated_cost = ROUND((kwh_consumed * %s)::numeric, 4)
            WHERE user_id = %s AND usage_date >= %s
            """,
            (Decimal(str(rate_per_kwh)), user_id, first_of_month),
        )
