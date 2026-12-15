"""Appliance management routes (list, create, update, toggle, delete)."""

from __future__ import annotations

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.db import execute_query, fetch_all, fetch_one
from app.utils.calculations import (
    APPLIANCE_CATEGORIES,
    EFFICIENCY_RATINGS,
    calculate_kwh,
    currency_symbol,
    get_active_tariff,
)
from app.utils.security import login_required

appliances_bp = Blueprint("appliances", __name__, url_prefix="/appliances")


def _parse_appliance_form(form) -> tuple[dict | None, str | None]:
    name = form.get("name", "").strip()
    category = form.get("category", "Other").strip()
    room = form.get("room", "General").strip() or "General"
    efficiency_rating = form.get("efficiency_rating", "Standard").strip() or "Standard"
    is_active = form.get("is_active") == "on"

    if len(name) < 2 or len(name) > 120:
        return None, "Appliance name must be between 2 and 120 characters."
    if category not in APPLIANCE_CATEGORIES:
        category = "Other"

    try:
        wattage = int(form.get("wattage", 0))
        quantity = int(form.get("quantity", 1))
        standby_watts = int(form.get("standby_watts", 0) or 0)
        default_hours = float(form.get("default_hours_per_day", 1.0))
    except (TypeError, ValueError):
        return None, "Please enter valid numeric values for wattage, quantity, and hours."

    if wattage <= 0 or wattage > 100000:
        return None, "Wattage must be between 1 and 100,000 Watts."
    if quantity < 1 or quantity > 100:
        return None, "Quantity must be between 1 and 100."
    if standby_watts < 0 or standby_watts > 5000:
        return None, "Standby watts must be between 0 and 5,000."
    if default_hours < 0 or default_hours > 24:
        return None, "Default daily hours must be between 0 and 24."

    return {
        "name": name,
        "category": category,
        "room": room[:60],
        "wattage": wattage,
        "quantity": quantity,
        "default_hours_per_day": round(default_hours, 2),
        "standby_watts": standby_watts,
        "efficiency_rating": efficiency_rating[:30],
        "is_active": is_active,
    }, None


@appliances_bp.route("")
@login_required
def index():
    user_id = g.user["id"]
    category_filter = request.args.get("category", "ALL").strip()
    search_q = request.args.get("q", "").strip().lower()

    appliances = fetch_all(
        """
        SELECT a.*,
               COALESCE(m.month_kwh, 0) AS month_kwh,
               COALESCE(m.log_count, 0) AS log_count
        FROM appliances a
        LEFT JOIN (
            SELECT appliance_id,
                   SUM(kwh_consumed) AS month_kwh,
                   COUNT(*) AS log_count
            FROM usage_records
            WHERE user_id = %s
              AND usage_date >= DATE_TRUNC('month', CURRENT_DATE)
            GROUP BY appliance_id
        ) m ON m.appliance_id = a.id
        WHERE a.user_id = %s
        ORDER BY a.is_active DESC, m.month_kwh DESC NULLS LAST, a.name ASC
        """,
        (user_id, user_id),
    )

    tariff = get_active_tariff(fetch_one, user_id)
    rate = float(tariff["rate_per_kwh"]) if tariff else 0.16
    sym = currency_symbol(tariff["currency"] if tariff else g.user["currency"])

    enriched = []
    total_active_watts = 0
    est_daily_kwh_total = 0.0
    for app in appliances:
        daily_kwh = float(calculate_kwh(app["wattage"], app["default_hours_per_day"], app["quantity"]))
        if app["is_active"]:
            total_active_watts += app["wattage"] * app["quantity"]
            est_daily_kwh_total += daily_kwh
        app["est_daily_kwh"] = round(daily_kwh, 2)
        app["est_monthly_cost"] = round(daily_kwh * 30 * rate, 2)
        app["month_kwh"] = round(float(app["month_kwh"]), 2)

        if category_filter != "ALL" and app["category"] != category_filter:
            continue
        if search_q and search_q not in app["name"].lower() and search_q not in app["room"].lower():
            continue
        enriched.append(app)

    return render_template(
        "appliances.html",
        appliances=enriched,
        all_count=len(appliances),
        active_count=sum(1 for a in appliances if a["is_active"]),
        total_kw=round(total_active_watts / 1000.0, 2),
        est_daily_kwh=round(est_daily_kwh_total, 2),
        est_monthly_bill=round(est_daily_kwh_total * 30 * rate, 2),
        categories=APPLIANCE_CATEGORIES,
        efficiencies=EFFICIENCY_RATINGS,
        selected_category=category_filter,
        search_q=request.args.get("q", ""),
        symbol=sym,
    )


@appliances_bp.route("/add", methods=["POST"])
@login_required
def add():
    parsed, error = _parse_appliance_form(request.form)
    if error:
        flash(error, "error")
        return redirect(url_for("appliances.index"))

    execute_query(
        """
        INSERT INTO appliances
            (user_id, name, category, room, wattage, quantity,
             default_hours_per_day, standby_watts, efficiency_rating, is_active)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            g.user["id"],
            parsed["name"],
            parsed["category"],
            parsed["room"],
            parsed["wattage"],
            parsed["quantity"],
            parsed["default_hours_per_day"],
            parsed["standby_watts"],
            parsed["efficiency_rating"],
            parsed["is_active"],
        ),
    )
    flash(f"Added appliance '{parsed['name']}'.", "success")
    return redirect(url_for("appliances.index"))


@appliances_bp.route("/<int:appliance_id>/edit", methods=["POST"])
@login_required
def edit(appliance_id: int):
    existing = fetch_one(
        "SELECT id FROM appliances WHERE id = %s AND user_id = %s",
        (appliance_id, g.user["id"]),
    )
    if not existing:
        flash("Appliance not found.", "error")
        return redirect(url_for("appliances.index"))

    parsed, error = _parse_appliance_form(request.form)
    if error:
        flash(error, "error")
        return redirect(url_for("appliances.index"))

    execute_query(
        """
        UPDATE appliances
        SET name = %s, category = %s, room = %s, wattage = %s, quantity = %s,
            default_hours_per_day = %s, standby_watts = %s, efficiency_rating = %s, is_active = %s
        WHERE id = %s AND user_id = %s
        """,
        (
            parsed["name"],
            parsed["category"],
            parsed["room"],
            parsed["wattage"],
            parsed["quantity"],
            parsed["default_hours_per_day"],
            parsed["standby_watts"],
            parsed["efficiency_rating"],
            parsed["is_active"],
            appliance_id,
            g.user["id"],
        ),
    )
    flash(f"Updated '{parsed['name']}'.", "success")
    return redirect(url_for("appliances.index"))


@appliances_bp.route("/<int:appliance_id>/toggle", methods=["POST"])
@login_required
def toggle(appliance_id: int):
    updated = execute_query(
        "UPDATE appliances SET is_active = NOT is_active WHERE id = %s AND user_id = %s",
        (appliance_id, g.user["id"]),
    )
    if updated == 0:
        flash("Appliance not found.", "error")
    else:
        flash("Appliance status updated.", "success")
    return redirect(url_for("appliances.index"))


@appliances_bp.route("/<int:appliance_id>/delete", methods=["POST"])
@login_required
def delete(appliance_id: int):
    deleted = execute_query(
        "DELETE FROM appliances WHERE id = %s AND user_id = %s",
        (appliance_id, g.user["id"]),
    )
    if deleted == 0:
        flash("Appliance not found.", "error")
    else:
        flash("Appliance and its associated usage logs were removed.", "info")
    return redirect(url_for("appliances.index"))
