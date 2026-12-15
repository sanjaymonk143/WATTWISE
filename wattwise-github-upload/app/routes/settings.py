"""Settings routes: Electricity Tariff management, Monthly Budgets, and Demo Data controls."""

from __future__ import annotations

from datetime import date, datetime

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.db import db_cursor, execute_query, fetch_all, fetch_one, get_db
from app.utils.calculations import CURRENCY_SYMBOLS, currency_symbol, sync_current_month_record_costs
from app.utils.security import login_required
from database.seed import seed_demo_data_for_user

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


def _parse_tariff_form(form) -> tuple[dict | None, str | None]:
    name = form.get("name", "").strip()
    currency = form.get("currency", "USD").strip().upper()
    effective_raw = form.get("effective_from", "").strip()

    if len(name) < 2 or len(name) > 120:
        return None, "Tariff plan name must be between 2 and 120 characters."

    if currency not in CURRENCY_SYMBOLS:
        currency = "USD"

    try:
        rate_per_kwh = float(form.get("rate_per_kwh", 0))
        fixed_monthly_charge = float(form.get("fixed_monthly_charge", 0) or 0)
        tax_percent = float(form.get("tax_percent", 0) or 0)
    except (TypeError, ValueError):
        return None, "Please enter valid numeric rates and charges."

    if rate_per_kwh < 0 or rate_per_kwh > 1000:
        return None, "Rate per kWh must be between 0 and 1,000."
    if fixed_monthly_charge < 0 or fixed_monthly_charge > 10000:
        return None, "Fixed monthly charge must be between 0 and 10,000."
    if tax_percent < 0 or tax_percent > 100:
        return None, "Tax percentage must be between 0 and 100."

    effective_from = date.today()
    if effective_raw:
        try:
            effective_from = datetime.strptime(effective_raw, "%Y-%m-%d").date()
        except ValueError:
            return None, "Invalid effective date."

    return {
        "name": name,
        "rate_per_kwh": round(rate_per_kwh, 4),
        "fixed_monthly_charge": round(fixed_monthly_charge, 2),
        "tax_percent": round(tax_percent, 2),
        "currency": currency,
        "effective_from": effective_from,
    }, None


@settings_bp.route("")
@login_required
def index():
    tariffs = fetch_all(
        "SELECT * FROM tariff WHERE user_id = %s ORDER BY is_active DESC, id DESC",
        (g.user["id"],),
    )
    return render_template(
        "settings.html",
        tariffs=tariffs,
        currencies=CURRENCY_SYMBOLS,
        symbol=currency_symbol(g.user["currency"]),
        today_iso=date.today().isoformat(),
    )


@settings_bp.route("/budget", methods=["POST"])
@login_required
def update_budget():
    try:
        budget_kwh = float(request.form.get("monthly_budget_kwh", 0))
        budget_amount = float(request.form.get("monthly_budget_amount", 0))
    except (TypeError, ValueError):
        flash("Please enter valid numeric budget targets.", "error")
        return redirect(url_for("settings.index"))

    if budget_kwh <= 0 or budget_amount <= 0:
        flash("Monthly budget targets must be greater than zero.", "error")
        return redirect(url_for("settings.index"))

    execute_query(
        """
        UPDATE users
        SET monthly_budget_kwh = %s, monthly_budget_amount = %s
        WHERE id = %s
        """,
        (round(budget_kwh, 2), round(budget_amount, 2), g.user["id"]),
    )
    flash("Monthly energy and cost budget targets updated.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.route("/tariff/add", methods=["POST"])
@login_required
def add_tariff():
    user_id = g.user["id"]
    parsed, error = _parse_tariff_form(request.form)
    if error:
        flash(error, "error")
        return redirect(url_for("settings.index"))

    make_active = request.form.get("is_active") == "on"
    existing_active = fetch_one(
        "SELECT id FROM tariff WHERE user_id = %s AND is_active = TRUE",
        (user_id,),
    )
    if not existing_active:
        make_active = True

    conn = get_db()
    with db_cursor(commit=True) as cur:
        if make_active:
            cur.execute("UPDATE tariff SET is_active = FALSE WHERE user_id = %s", (user_id,))
        cur.execute(
            """
            INSERT INTO tariff
                (user_id, name, rate_per_kwh, fixed_monthly_charge,
                 tax_percent, currency, is_active, effective_from)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                parsed["name"],
                parsed["rate_per_kwh"],
                parsed["fixed_monthly_charge"],
                parsed["tax_percent"],
                parsed["currency"],
                make_active,
                parsed["effective_from"],
            ),
        )
        if make_active:
            sync_current_month_record_costs(conn, user_id, parsed["rate_per_kwh"])

    flash(f"Tariff plan '{parsed['name']}' created.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.route("/tariff/<int:tariff_id>/edit", methods=["POST"])
@login_required
def edit_tariff(tariff_id: int):
    user_id = g.user["id"]
    existing = fetch_one(
        "SELECT id, is_active FROM tariff WHERE id = %s AND user_id = %s",
        (tariff_id, user_id),
    )
    if not existing:
        flash("Tariff plan not found.", "error")
        return redirect(url_for("settings.index"))

    parsed, error = _parse_tariff_form(request.form)
    if error:
        flash(error, "error")
        return redirect(url_for("settings.index"))

    conn = get_db()
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            UPDATE tariff
            SET name = %s, rate_per_kwh = %s, fixed_monthly_charge = %s,
                tax_percent = %s, currency = %s, effective_from = %s
            WHERE id = %s AND user_id = %s
            """,
            (
                parsed["name"],
                parsed["rate_per_kwh"],
                parsed["fixed_monthly_charge"],
                parsed["tax_percent"],
                parsed["currency"],
                parsed["effective_from"],
                tariff_id,
                user_id,
            ),
        )
        if existing["is_active"]:
            sync_current_month_record_costs(conn, user_id, parsed["rate_per_kwh"])

    flash(f"Updated tariff '{parsed['name']}'.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.route("/tariff/<int:tariff_id>/activate", methods=["POST"])
@login_required
def activate_tariff(tariff_id: int):
    user_id = g.user["id"]
    target = fetch_one(
        "SELECT id, name, rate_per_kwh FROM tariff WHERE id = %s AND user_id = %s",
        (tariff_id, user_id),
    )
    if not target:
        flash("Tariff plan not found.", "error")
        return redirect(url_for("settings.index"))

    conn = get_db()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE tariff SET is_active = FALSE WHERE user_id = %s", (user_id,))
        cur.execute(
            "UPDATE tariff SET is_active = TRUE WHERE id = %s AND user_id = %s",
            (tariff_id, user_id),
        )
        sync_current_month_record_costs(conn, user_id, float(target["rate_per_kwh"]))

    flash(f"'{target['name']}' is now your active billing tariff.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.route("/tariff/<int:tariff_id>/delete", methods=["POST"])
@login_required
def delete_tariff(tariff_id: int):
    user_id = g.user["id"]
    target = fetch_one(
        "SELECT id, is_active FROM tariff WHERE id = %s AND user_id = %s",
        (tariff_id, user_id),
    )
    if not target:
        flash("Tariff plan not found.", "error")
        return redirect(url_for("settings.index"))

    count_row = fetch_one("SELECT COUNT(*) AS cnt FROM tariff WHERE user_id = %s", (user_id,))
    if count_row and count_row["cnt"] <= 1:
        flash("You must keep at least one tariff plan configured.", "warning")
        return redirect(url_for("settings.index"))

    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM tariff WHERE id = %s AND user_id = %s", (tariff_id, user_id))
        if target["is_active"]:
            cur.execute(
                """
                UPDATE tariff SET is_active = TRUE
                WHERE id = (SELECT id FROM tariff WHERE user_id = %s ORDER BY id DESC LIMIT 1)
                """,
                (user_id,),
            )

    flash("Tariff plan deleted.", "info")
    return redirect(url_for("settings.index"))


@settings_bp.route("/demo/seed", methods=["POST"])
@login_required
def seed_sample_for_me():
    """Populate realistic appliances & 6-month usage data for the current user if empty."""
    user_id = g.user["id"]
    existing = fetch_one("SELECT COUNT(*) AS cnt FROM appliances WHERE user_id = %s", (user_id,))
    if existing and existing["cnt"] > 0:
        flash("You already have appliances configured. Sample seeding only runs on empty accounts.", "info")
        return redirect(url_for("settings.index"))

    conn = get_db()
    seed_demo_data_for_user(conn, user_id)
    conn.commit()
    flash("Loaded 10 sample home appliances and 6 months of usage history.", "success")
    return redirect(url_for("dashboard.index"))
