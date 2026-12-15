"""Daily electricity usage recording, filtering, editing, batch logging, and CSV export."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime

from flask import Blueprint, Response, flash, g, redirect, render_template, request, url_for

from app.db import db_cursor, execute_query, fetch_all, fetch_one
from app.utils.calculations import (
    calculate_kwh,
    currency_symbol,
    get_active_tariff,
    parse_month_param,
)
from app.utils.security import login_required

usage_bp = Blueprint("usage", __name__, url_prefix="/usage")


def _parse_date(date_str: str | None) -> date | None:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


@usage_bp.route("")
@login_required
def index():
    user_id = g.user["id"]
    month_param = request.args.get("month")
    appliance_filter = request.args.get("appliance_id", "ALL").strip()

    year, month, start_date, end_date = parse_month_param(month_param)
    selected_month = f"{year:04d}-{month:02d}"

    tariff = get_active_tariff(fetch_one, user_id)
    rate = float(tariff["rate_per_kwh"]) if tariff else 0.16
    sym = currency_symbol(tariff["currency"] if tariff else g.user["currency"])

    appliances = fetch_all(
        """
        SELECT id, name, category, wattage, quantity, default_hours_per_day, is_active
        FROM appliances
        WHERE user_id = %s
        ORDER BY is_active DESC, name ASC
        """,
        (user_id,),
    )

    params: list = [user_id, start_date, end_date]
    app_clause = ""
    if appliance_filter != "ALL" and appliance_filter.isdigit():
        app_clause = " AND u.appliance_id = %s"
        params.append(int(appliance_filter))

    records = fetch_all(
        f"""
        SELECT u.*, a.name AS appliance_name, a.category, a.room
        FROM usage_records u
        JOIN appliances a ON a.id = u.appliance_id
        WHERE u.user_id = %s AND u.usage_date BETWEEN %s AND %s {app_clause}
        ORDER BY u.usage_date DESC, u.id DESC
        """,
        tuple(params),
    )

    total_kwh = round(sum(float(r["kwh_consumed"]) for r in records), 2)
    total_hours = round(sum(float(r["hours_used"]) for r in records), 1)
    total_cost = round(total_kwh * rate, 2)

    return render_template(
        "usage.html",
        records=records,
        appliances=appliances,
        active_appliances=[a for a in appliances if a["is_active"]],
        selected_month=selected_month,
        selected_appliance=appliance_filter,
        total_kwh=total_kwh,
        total_hours=total_hours,
        total_cost=total_cost,
        rate_per_kwh=rate,
        symbol=sym,
        today_iso=date.today().isoformat(),
    )


@usage_bp.route("/add", methods=["POST"])
@login_required
def add():
    user_id = g.user["id"]
    next_target = request.form.get("next") or url_for("usage.index")

    try:
        appliance_id = int(request.form.get("appliance_id", 0))
        hours_used = float(request.form.get("hours_used", 0))
        quantity_used = int(request.form.get("quantity_used", 1))
    except (TypeError, ValueError):
        flash("Please enter valid numbers for appliance, hours, and quantity.", "error")
        return redirect(next_target)

    usage_date = _parse_date(request.form.get("usage_date"))
    if not usage_date:
        flash("Please provide a valid usage date.", "error")
        return redirect(next_target)

    if hours_used <= 0 or hours_used > 24:
        flash("Hours used must be greater than 0 and at most 24 hours per day.", "error")
        return redirect(next_target)

    if quantity_used < 1 or quantity_used > 100:
        flash("Quantity used must be between 1 and 100.", "error")
        return redirect(next_target)

    appliance = fetch_one(
        "SELECT id, name, wattage FROM appliances WHERE id = %s AND user_id = %s",
        (appliance_id, user_id),
    )
    if not appliance:
        flash("Selected appliance does not belong to your account.", "error")
        return redirect(next_target)

    tariff = get_active_tariff(fetch_one, user_id)
    rate = float(tariff["rate_per_kwh"]) if tariff else 0.16

    kwh = calculate_kwh(appliance["wattage"], hours_used, quantity_used)
    est_cost = round(float(kwh) * rate, 4)
    notes = request.form.get("notes", "").strip()[:255]

    execute_query(
        """
        INSERT INTO usage_records
            (user_id, appliance_id, usage_date, hours_used, quantity_used,
             wattage_snapshot, kwh_consumed, estimated_cost, notes)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            user_id,
            appliance_id,
            usage_date,
            round(hours_used, 2),
            quantity_used,
            appliance["wattage"],
            kwh,
            est_cost,
            notes,
        ),
    )
    flash(f"Logged {float(kwh):.2f} kWh for {appliance['name']} on {usage_date.isoformat()}.", "success")
    if next_target.startswith("/") and not next_target.startswith("//"):
        return redirect(next_target)
    return redirect(url_for("usage.index", month=usage_date.strftime("%Y-%m")))


@usage_bp.route("/batch", methods=["POST"])
@login_required
def batch_add():
    """Log daily usage for all selected active appliances using their default or custom hours."""
    user_id = g.user["id"]
    usage_date = _parse_date(request.form.get("usage_date"))
    if not usage_date:
        flash("Please choose a valid date for batch logging.", "error")
        return redirect(url_for("usage.index"))

    selected_ids = request.form.getlist("appliance_ids")
    if not selected_ids:
        flash("Select at least one appliance to log.", "warning")
        return redirect(url_for("usage.index"))

    appliances = fetch_all(
        "SELECT id, wattage, quantity, default_hours_per_day FROM appliances WHERE user_id = %s",
        (user_id,),
    )
    app_map = {a["id"]: a for a in appliances}

    tariff = get_active_tariff(fetch_one, user_id)
    rate = float(tariff["rate_per_kwh"]) if tariff else 0.16

    rows_to_insert = []
    total_kwh_added = 0.0
    for raw_id in selected_ids:
        if not raw_id.isdigit():
            continue
        aid = int(raw_id)
        app = app_map.get(aid)
        if not app:
            continue
        hours_raw = request.form.get(f"hours_{aid}")
        try:
            hours = float(hours_raw) if hours_raw else float(app["default_hours_per_day"])
        except ValueError:
            hours = float(app["default_hours_per_day"])

        if hours <= 0 or hours > 24:
            continue

        qty = int(app["quantity"])
        kwh = calculate_kwh(app["wattage"], hours, qty)
        est_cost = round(float(kwh) * rate, 4)
        total_kwh_added += float(kwh)
        rows_to_insert.append(
            (
                user_id,
                aid,
                usage_date,
                round(hours, 2),
                qty,
                app["wattage"],
                kwh,
                est_cost,
                "Quick daily batch log",
            )
        )

    if not rows_to_insert:
        flash("No valid appliance hours were provided (must be > 0 and <= 24).", "warning")
        return redirect(url_for("usage.index"))

    with db_cursor(commit=True) as cur:
        cur.executemany(
            """
            INSERT INTO usage_records
                (user_id, appliance_id, usage_date, hours_used, quantity_used,
                 wattage_snapshot, kwh_consumed, estimated_cost, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            rows_to_insert,
        )

    flash(
        f"Logged {len(rows_to_insert)} appliances ({total_kwh_added:.2f} kWh total) for {usage_date.isoformat()}.",
        "success",
    )
    return redirect(url_for("usage.index", month=usage_date.strftime("%Y-%m")))


@usage_bp.route("/<int:record_id>/edit", methods=["POST"])
@login_required
def edit(record_id: int):
    user_id = g.user["id"]
    record = fetch_one(
        """
        SELECT u.id, u.appliance_id, a.wattage
        FROM usage_records u
        JOIN appliances a ON a.id = u.appliance_id
        WHERE u.id = %s AND u.user_id = %s
        """,
        (record_id, user_id),
    )
    if not record:
        flash("Usage record not found.", "error")
        return redirect(url_for("usage.index"))

    usage_date = _parse_date(request.form.get("usage_date"))
    try:
        hours_used = float(request.form.get("hours_used", 0))
        quantity_used = int(request.form.get("quantity_used", 1))
    except (TypeError, ValueError):
        flash("Invalid hours or quantity value.", "error")
        return redirect(url_for("usage.index"))

    if not usage_date or hours_used <= 0 or hours_used > 24 or quantity_used < 1 or quantity_used > 100:
        flash("Please verify date, hours (0-24), and quantity (1-100).", "error")
        return redirect(url_for("usage.index"))

    tariff = get_active_tariff(fetch_one, user_id)
    rate = float(tariff["rate_per_kwh"]) if tariff else 0.16

    kwh = calculate_kwh(record["wattage"], hours_used, quantity_used)
    est_cost = round(float(kwh) * rate, 4)
    notes = request.form.get("notes", "").strip()[:255]

    execute_query(
        """
        UPDATE usage_records
        SET usage_date = %s, hours_used = %s, quantity_used = %s,
            wattage_snapshot = %s, kwh_consumed = %s, estimated_cost = %s, notes = %s
        WHERE id = %s AND user_id = %s
        """,
        (
            usage_date,
            round(hours_used, 2),
            quantity_used,
            record["wattage"],
            kwh,
            est_cost,
            notes,
            record_id,
            user_id,
        ),
    )
    flash("Usage record updated.", "success")
    return redirect(url_for("usage.index", month=usage_date.strftime("%Y-%m")))


@usage_bp.route("/<int:record_id>/delete", methods=["POST"])
@login_required
def delete(record_id: int):
    deleted = execute_query(
        "DELETE FROM usage_records WHERE id = %s AND user_id = %s",
        (record_id, g.user["id"]),
    )
    if deleted == 0:
        flash("Usage record not found.", "error")
    else:
        flash("Usage record deleted.", "info")
    return redirect(url_for("usage.index", month=request.form.get("month")))


@usage_bp.route("/export")
@login_required
def export_csv():
    user_id = g.user["id"]
    year, month, start_date, end_date = parse_month_param(request.args.get("month"))
    records = fetch_all(
        """
        SELECT u.usage_date, a.name AS appliance_name, a.category, a.room,
               u.wattage_snapshot, u.quantity_used, u.hours_used,
               u.kwh_consumed, u.estimated_cost, u.notes
        FROM usage_records u
        JOIN appliances a ON a.id = u.appliance_id
        WHERE u.user_id = %s AND u.usage_date BETWEEN %s AND %s
        ORDER BY u.usage_date DESC, u.id DESC
        """,
        (user_id, start_date, end_date),
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Date", "Appliance", "Category", "Room", "Wattage (W)", "Qty", "Hours", "kWh", "Est. Cost", "Notes"]
    )
    for r in records:
        writer.writerow(
            [
                r["usage_date"].isoformat(),
                r["appliance_name"],
                r["category"],
                r["room"],
                r["wattage_snapshot"],
                r["quantity_used"],
                f"{float(r['hours_used']):.2f}",
                f"{float(r['kwh_consumed']):.4f}",
                f"{float(r['estimated_cost']):.4f}",
                r["notes"],
            ]
        )

    filename = f"wattwise_usage_{year:04d}_{month:02d}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
