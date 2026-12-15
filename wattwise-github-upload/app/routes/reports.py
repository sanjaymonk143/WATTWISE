"""Monthly Reports routes with bill breakdown, category insights, and CSV export."""

from __future__ import annotations

import calendar
import csv
import io

from flask import Blueprint, Response, g, render_template, request

from app.db import fetch_all, fetch_one
from app.utils.calculations import (
    calculate_bill,
    currency_symbol,
    get_active_tariff,
    parse_month_param,
    previous_month,
)
from app.utils.security import login_required

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _build_monthly_report(user_id: int, month_param: str | None) -> dict:
    year, month, start_date, end_date = parse_month_param(month_param)
    py, pm, prev_start, prev_end = previous_month(year, month)
    days_in_month = calendar.monthrange(year, month)[1]
    selected_month = f"{year:04d}-{month:02d}"
    month_label = f"{calendar.month_name[month]} {year}"

    tariff = get_active_tariff(fetch_one, user_id)
    user_currency = g.user["currency"]
    sym = currency_symbol(tariff["currency"] if tariff else user_currency)

    totals = fetch_one(
        """
        SELECT COALESCE(SUM(kwh_consumed), 0) AS total_kwh,
               COALESCE(SUM(hours_used), 0) AS total_hours,
               COUNT(*) AS total_logs,
               COUNT(DISTINCT usage_date) AS active_days
        FROM usage_records
        WHERE user_id = %s AND usage_date BETWEEN %s AND %s
        """,
        (user_id, start_date, end_date),
    ) or {"total_kwh": 0, "total_hours": 0, "total_logs": 0, "active_days": 0}

    prev_totals = fetch_one(
        """
        SELECT COALESCE(SUM(kwh_consumed), 0) AS total_kwh
        FROM usage_records
        WHERE user_id = %s AND usage_date BETWEEN %s AND %s
        """,
        (user_id, prev_start, prev_end),
    ) or {"total_kwh": 0}

    total_kwh = round(float(totals["total_kwh"]), 2)
    prev_kwh = round(float(prev_totals["total_kwh"]), 2)
    bill = calculate_bill(total_kwh, tariff, user_currency)
    prev_bill = calculate_bill(prev_kwh, tariff, user_currency)

    rate = float(bill["rate_per_kwh"])

    # Appliance breakdown
    appliance_rows = fetch_all(
        """
        SELECT a.name, a.category, a.room, a.wattage,
               COALESCE(SUM(u.hours_used), 0) AS hours,
               COALESCE(SUM(u.kwh_consumed), 0) AS kwh,
               COUNT(u.id) AS logs
        FROM appliances a
        JOIN usage_records u ON u.appliance_id = a.id
        WHERE u.user_id = %s AND u.usage_date BETWEEN %s AND %s
        GROUP BY a.id, a.name, a.category, a.room, a.wattage
        ORDER BY kwh DESC
        """,
        (user_id, start_date, end_date),
    )

    appliances_report = [
        {
            "name": r["name"],
            "category": r["category"],
            "room": r["room"],
            "wattage": r["wattage"],
            "hours": round(float(r["hours"]), 1),
            "kwh": round(float(r["kwh"]), 2),
            "energy_cost": round(float(r["kwh"]) * rate, 2),
            "share_pct": round((float(r["kwh"]) / total_kwh) * 100, 1) if total_kwh > 0 else 0.0,
            "logs": int(r["logs"]),
        }
        for r in appliance_rows
    ]

    # Category breakdown
    category_rows = fetch_all(
        """
        SELECT a.category, COALESCE(SUM(u.kwh_consumed), 0) AS kwh
        FROM usage_records u
        JOIN appliances a ON a.id = u.appliance_id
        WHERE u.user_id = %s AND u.usage_date BETWEEN %s AND %s
        GROUP BY a.category
        ORDER BY kwh DESC
        """,
        (user_id, start_date, end_date),
    )
    categories_report = [
        {
            "category": r["category"],
            "kwh": round(float(r["kwh"]), 2),
            "cost": round(float(r["kwh"]) * rate, 2),
            "share_pct": round((float(r["kwh"]) / total_kwh) * 100, 1) if total_kwh > 0 else 0.0,
        }
        for r in category_rows
    ]

    # Peak & Lowest days
    daily_rows = fetch_all(
        """
        SELECT usage_date, COALESCE(SUM(kwh_consumed), 0) AS kwh
        FROM usage_records
        WHERE user_id = %s AND usage_date BETWEEN %s AND %s
        GROUP BY usage_date
        ORDER BY usage_date
        """,
        (user_id, start_date, end_date),
    )
    peak_day = max(daily_rows, key=lambda r: float(r["kwh"]), default=None)
    low_day = min(daily_rows, key=lambda r: float(r["kwh"]), default=None)

    active_days = max(1, int(totals["active_days"] or 0))
    budget_kwh = float(g.user["monthly_budget_kwh"])
    budget_amount = float(g.user["monthly_budget_amount"])

    # CO2 footprint estimate (~0.417 kg CO2 per kWh global grid average)
    co2_kg = round(total_kwh * 0.417, 1)

    return {
        "selected_month": selected_month,
        "month_label": month_label,
        "prev_month_label": f"{calendar.month_name[pm]} {py}",
        "days_in_month": days_in_month,
        "active_days": int(totals["active_days"] or 0),
        "total_logs": int(totals["total_logs"] or 0),
        "total_hours": round(float(totals["total_hours"] or 0), 1),
        "total_kwh": total_kwh,
        "prev_kwh": prev_kwh,
        "kwh_diff": round(total_kwh - prev_kwh, 2),
        "avg_daily_kwh": round(total_kwh / active_days, 2) if totals["active_days"] else 0.0,
        "avg_daily_cost": round(bill["total_bill"] / active_days, 2) if totals["active_days"] else 0.0,
        "bill": bill,
        "prev_bill": prev_bill,
        "symbol": sym,
        "budget_kwh": budget_kwh,
        "budget_amount": budget_amount,
        "budget_kwh_pct": round((total_kwh / budget_kwh) * 100, 1) if budget_kwh > 0 else 0.0,
        "budget_amt_pct": round((bill["total_bill"] / budget_amount) * 100, 1) if budget_amount > 0 else 0.0,
        "co2_kg": co2_kg,
        "peak_day": {
            "date": peak_day["usage_date"].strftime("%b %d, %Y"),
            "kwh": round(float(peak_day["kwh"]), 2),
        }
        if peak_day
        else None,
        "low_day": {
            "date": low_day["usage_date"].strftime("%b %d, %Y"),
            "kwh": round(float(low_day["kwh"]), 2),
        }
        if low_day
        else None,
        "appliances": appliances_report,
        "categories": categories_report,
        "daily_series": {
            "labels": [r["usage_date"].strftime("%b %d") for r in daily_rows],
            "kwh": [round(float(r["kwh"]), 2) for r in daily_rows],
        },
    }


@reports_bp.route("")
@login_required
def index():
    report = _build_monthly_report(g.user["id"], request.args.get("month"))
    return render_template("reports.html", report=report)


@reports_bp.route("/export")
@login_required
def export_csv():
    report = _build_monthly_report(g.user["id"], request.args.get("month"))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["WattWise Monthly Energy Report", report["month_label"]])
    writer.writerow(["Total kWh", report["total_kwh"]])
    writer.writerow(["Tariff Plan", report["bill"]["tariff_name"]])
    writer.writerow(["Energy Charge", f"{report['symbol']}{report['bill']['energy_charge']:.2f}"])
    writer.writerow(["Fixed Charge", f"{report['symbol']}{report['bill']['fixed_charge']:.2f}"])
    writer.writerow(["Tax", f"{report['symbol']}{report['bill']['tax_amount']:.2f}"])
    writer.writerow(["Estimated Total Bill", f"{report['symbol']}{report['bill']['total_bill']:.2f}"])
    writer.writerow([])
    writer.writerow(["Appliance", "Category", "Room", "Wattage (W)", "Hours", "kWh", "Share %", "Energy Cost"])
    for a in report["appliances"]:
        writer.writerow(
            [
                a["name"],
                a["category"],
                a["room"],
                a["wattage"],
                a["hours"],
                a["kwh"],
                f"{a['share_pct']}%",
                f"{report['symbol']}{a['energy_cost']:.2f}",
            ]
        )

    filename = f"wattwise_monthly_report_{report['selected_month']}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
