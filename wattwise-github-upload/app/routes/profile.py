"""User profile and password management routes."""

from __future__ import annotations

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import execute_query, fetch_one
from app.utils.calculations import CURRENCY_SYMBOLS, currency_symbol
from app.utils.security import login_required, validate_email, validate_password

profile_bp = Blueprint("profile", __name__, url_prefix="/profile")


@profile_bp.route("", methods=["GET", "POST"])
@login_required
def index():
    user_id = g.user["id"]

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        currency = request.form.get("currency", "USD").strip().upper()
        timezone = request.form.get("timezone", "UTC").strip()[:64] or "UTC"

        if len(full_name) < 2 or len(full_name) > 120:
            flash("Full name must be between 2 and 120 characters.", "error")
            return redirect(url_for("profile.index"))

        if not validate_email(email):
            flash("Please provide a valid email address.", "error")
            return redirect(url_for("profile.index"))

        if currency not in CURRENCY_SYMBOLS:
            currency = "USD"

        conflict = fetch_one(
            "SELECT id FROM users WHERE email = %s AND id <> %s",
            (email, user_id),
        )
        if conflict:
            flash("That email address is already used by another account.", "error")
            return redirect(url_for("profile.index"))

        execute_query(
            """
            UPDATE users
            SET full_name = %s, email = %s, currency = %s, timezone = %s
            WHERE id = %s
            """,
            (full_name, email, currency, timezone, user_id),
        )
        flash("Profile information updated.", "success")
        return redirect(url_for("profile.index"))

    stats = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM appliances WHERE user_id = %s) AS appliance_count,
            (SELECT COUNT(*) FROM usage_records WHERE user_id = %s) AS record_count,
            (SELECT COALESCE(SUM(kwh_consumed), 0) FROM usage_records WHERE user_id = %s) AS lifetime_kwh,
            (SELECT COUNT(*) FROM tariff WHERE user_id = %s) AS tariff_count
        """,
        (user_id, user_id, user_id, user_id),
    ) or {"appliance_count": 0, "record_count": 0, "lifetime_kwh": 0, "tariff_count": 0}

    return render_template(
        "profile.html",
        stats=stats,
        currencies=CURRENCY_SYMBOLS,
        symbol=currency_symbol(g.user["currency"]),
    )


@profile_bp.route("/password", methods=["POST"])
@login_required
def change_password():
    user_id = g.user["id"]
    current_pw = request.form.get("current_password", "")
    new_pw = request.form.get("new_password", "")
    confirm_pw = request.form.get("confirm_password", "")

    row = fetch_one("SELECT password_hash FROM users WHERE id = %s", (user_id,))
    if not row or not check_password_hash(row["password_hash"], current_pw):
        flash("Current password is incorrect.", "error")
        return redirect(url_for("profile.index"))

    pw_err = validate_password(new_pw)
    if pw_err:
        flash(pw_err, "error")
        return redirect(url_for("profile.index"))

    if new_pw != confirm_pw:
        flash("New passwords do not match.", "error")
        return redirect(url_for("profile.index"))

    execute_query(
        "UPDATE users SET password_hash = %s WHERE id = %s",
        (generate_password_hash(new_pw), user_id),
    )
    flash("Your password has been updated securely.", "success")
    return redirect(url_for("profile.index"))
