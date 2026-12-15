"""Dashboard view and interactive Chart.js JSON endpoints."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from flask import Blueprint, g, jsonify, render_template, request

from app.db import fetch_all, fetch_one
from app.utils.calculations import (
    calculate_bill,
    currency_symbol,
    get_active_tariff,
    parse_month_param,
    previous_month,
)
from app.utils.security import login_required

dashboard_bp = Blueprint("dashboard", __name__)


def build_dashboard_payload(user_id: int, month_str: str | None) -> dict:
    """Aggregate KPIs, daily line series, 6-month comparison, and appliance breakdown."""
    year, month, start_date, end_date = parse_month_param(month_str)
    py, pm, prev_start, prev_end = previous_month(year, month)
    days_in_month = calendar.monthrange(year, month)[1]
    selected_month = f"{year:04d}-{month:02d}"
    month_label = f"{calendar.month_name[month]} {year}"

    tariff = get_active_tariff(fetch_one, user_id)
    user_currency = g.user["currency"]
    sym = currency_symbol(tariff["currency"] if tariff else user_currency)

    # Current month totals
    cur_totals = fetch_one(
        """
        SELECT COALESCE(SUM(kwh_consumed), 0) AS total_kwh,
               COUNT(*) AS record_count,
               COUNT(DISTINCT usage_date) AS active_days
        FROM usage_records
        WHERE user_id = %s AND usage_date BETWEEN %s AND %s
        """,
        (user_id, start_date, end_date),
    ) or {"total_kwh": 0, "record_count": 0, "active_days": 0}

    prev_totals = fetch_one(
        """
        SELECT COALESCE(SUM(kwh_consumed), 0) AS total_kwh
        FROM usage_records
        WHERE user_id = %s AND usage_date BETWEEN %s AND %s
        """,
        (user_id, prev_start, prev_end),
    ) or {"total_kwh": 0}

    total_kwh = round(float(cur_totals["total_kwh"]), 2)
    prev_kwh = round(float(prev_totals["total_kwh"]), 2)
    bill_info = calculate_bill(total_kwh, tariff, user_currency)
    prev_bill_info = calculate_bill(prev_kwh, tariff, user_currency)

    if prev_kwh > 0:
        kwh_delta_pct = round(((total_kwh - prev_kwh) / prev_kwh) * 100, 1)
    else:
        kwh_delta_pct = 0.0

    # Appliance summary
    app_stats = fetch_one(
        """
        SELECT COUNT(*) AS total_count,
               COUNT(*) FILTER (WHERE is_active) AS active_count,
               COALESCE(SUM(wattage * quantity) FILTER (WHERE is_active), 0) AS active_watts
        FROM appliances
        WHERE user_id = %s
        """,
        (user_id,),
    ) or {"total_count": 0, "active_count": 0, "active_watts": 0}

    # Elapsed days in selected month for realistic daily average
    today = date.today()
    if year == today.year and month == today.month:
        elapsed_days = max(1, today.day)
    else:
        elapsed_days = max(1, int(cur_totals["active_days"] or days_in_month))
    daily_avg_kwh = round(total_kwh / elapsed_days, 2)

    # Daily consumption series (all days of month)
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
    daily_map = {r["usage_date"]: round(float(r["kwh"]), 3) for r in daily_rows}

    daily_labels = []
    daily_kwh = []
    daily_cost = []
    rate = float(bill_info["rate_per_kwh"])
    peak_day_kwh = 0.0
    peak_day_label = "—"

    for day_num in range(1, days_in_month + 1):
        d = date(year, month, day_num)
        val = daily_map.get(d, 0.0)
        label = d.strftime("%b %d")
        daily_labels.append(label)
        daily_kwh.append(round(val, 2))
        daily_cost.append(round(val * rate, 2))
        if val > peak_day_kwh:
            peak_day_kwh = round(val, 2)
            peak_day_label = label

    # 6-month comparison series ending at selected month
    months_window = []
    cy, cm = year, month
    for _ in range(6):
        months_window.append((cy, cm))
        if cm == 1:
            cy -= 1
            cm = 12
        else:
            cm -= 1
    months_window.reverse()

    win_start = date(months_window[0][0], months_window[0][1], 1)
    win_last = calendar.monthrange(months_window[-1][0], months_window[-1][1])[1]
    win_end = date(months_window[-1][0], months_window[-1][1], win_last)

    monthly_rows = fetch_all(
        """
        SELECT EXTRACT(YEAR FROM usage_date)::int AS y,
               EXTRACT(MONTH FROM usage_date)::int AS m,
               COALESCE(SUM(kwh_consumed), 0) AS kwh
        FROM usage_records
        WHERE user_id = %s AND usage_date BETWEEN %s AND %s
        GROUP BY y, m
        """,
        (user_id, win_start, win_end),
    )
    monthly_map = {(r["y"], r["m"]): round(float(r["kwh"]), 2) for r in monthly_rows}

    monthly_labels = []
    monthly_kwh = []
    monthly_bills = []
    for wy, wm in months_window:
        mkwh = monthly_map.get((wy, wm), 0.0)
        mbill = calculate_bill(mkwh, tariff, user_currency)["total_bill"]
        monthly_labels.append(f"{calendar.month_abbr[wm]} {str(wy)[2:]}")
        monthly_kwh.append(mkwh)
        monthly_bills.append(mbill)

    # Appliance-wise breakdown for selected month
    appliance_rows = fetch_all(
        """
        SELECT a.id, a.name, a.category, a.wattage,
               COALESCE(SUM(u.kwh_consumed), 0) AS kwh,
               COALESCE(SUM(u.hours_used), 0) AS hours
        FROM appliances a
        LEFT JOIN usage_records u
            ON u.appliance_id = a.id
           AND u.user_id = %s
           AND u.usage_date BETWEEN %s AND %s
        WHERE a.user_id = %s
        GROUP BY a.id, a.name, a.category, a.wattage
        HAVING COALESCE(SUM(u.kwh_consumed), 0) > 0
        ORDER BY kwh DESC
        """,
        (user_id, start_date, end_date, user_id),
    )

    appliance_labels = [r["name"] for r in appliance_rows]
    appliance_kwh = [round(float(r["kwh"]), 2) for r in appliance_rows]
    appliance_items = [
        {
            "id": r["id"],
            "name": r["name"],
            "category": r["category"],
            "wattage": r["wattage"],
            "kwh": round(float(r["kwh"]), 2),
            "hours": round(float(r["hours"]), 1),
            "cost": round(float(r["kwh"]) * rate, 2),
            "share_pct": round((float(r["kwh"]) / total_kwh) * 100, 1) if total_kwh > 0 else 0.0,
        }
        for r in appliance_rows
    ]

    # Budget progress
    budget_kwh = float(g.user["monthly_budget_kwh"])
    budget_pct = round(min(150.0, (total_kwh / budget_kwh) * 100), 1) if budget_kwh > 0 else 0.0

    # Active appliances list for quick-log modal
    appliances_list = fetch_all(
        """
        SELECT id, name, category, wattage, quantity, default_hours_per_day
        FROM appliances
        WHERE user_id = %s AND is_active = TRUE
        ORDER BY name
        """,
        (user_id,),
    )

    # Recent 8 usage records
    recent_records = fetch_all(
        """
        SELECT u.id, u.usage_date, u.hours_used, u.quantity_used,
               u.wattage_snapshot, u.kwh_consumed, u.estimated_cost, u.notes,
               a.name AS appliance_name, a.category
        FROM usage_records u
        JOIN appliances a ON a.id = u.appliance_id
        WHERE u.user_id = %s
        ORDER BY u.usage_date DESC, u.id DESC
        LIMIT 8
        """,
        (user_id,),
    )

    return {
        "selected_month": selected_month,
        "month_label": month_label,
        "prev_month_label": f"{calendar.month_abbr[pm]} {py}",
        "symbol": sym,
        "kpis": {
            "total_kwh": total_kwh,
            "prev_kwh": prev_kwh,
            "kwh_delta_pct": kwh_delta_pct,
            "estimated_bill": bill_info["total_bill"],
            "prev_bill": prev_bill_info["total_bill"],
            "bill_breakdown": bill_info,
            "total_appliances": int(app_stats["total_count"]),
            "active_appliances": int(app_stats["active_count"]),
            "connected_kw": round(float(app_stats["active_watts"]) / 1000.0, 2),
            "daily_avg_kwh": daily_avg_kwh,
            "peak_day_kwh": peak_day_kwh,
            "peak_day_label": peak_day_label,
            "record_count": int(cur_totals["record_count"]),
            "budget_kwh": budget_kwh,
            "budget_pct": budget_pct,
        },
        "charts": {
            "daily": {
                "labels": daily_labels,
                "kwh": daily_kwh,
                "cost": daily_cost,
                "budget_daily": round(budget_kwh / days_in_month, 2),
            },
            "monthly": {
                "labels": monthly_labels,
                "kwh": monthly_kwh,
                "bills": monthly_bills,
            },
            "appliance": {
                "labels": appliance_labels,
                "kwh": appliance_kwh,
            },
        },
        "top_appliances": appliance_items[:6],
        "appliances_list": appliances_list,
        "recent_records": recent_records,
        "today_iso": date.today().isoformat(),
    }


@dashboard_bp.route("/dashboard")
@login_required
def index():
    month_param = request.args.get("month")
    data = build_dashboard_payload(g.user["id"], month_param)
    return render_template("dashboard.html", data=data)


@dashboard_bp.route("/api/dashboard/charts")
@login_required
def charts_api():
    month_param = request.args.get("month")
    data = build_dashboard_payload(g.user["id"], month_param)
    return jsonify(
        {
            "selected_month": data["selected_month"],
            "month_label": data["month_label"],
            "symbol": data["symbol"],
            "kpis": data["kpis"],
            "charts": data["charts"],
        }
    )
