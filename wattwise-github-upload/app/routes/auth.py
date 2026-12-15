"""Authentication routes: register, login, demo-login, logout."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import db_cursor, fetch_one, get_db
from app.utils.calculations import CURRENCY_SYMBOLS
from app.utils.security import validate_email, validate_password
from database.seed import DEMO_USER_EMAIL, DEMO_USER_PASSWORD, ensure_demo_user

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.get("user") is not None:
        return redirect(url_for("dashboard.index"))

    form_data = {"full_name": "", "email": "", "currency": "USD"}

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        currency = request.form.get("currency", "USD").strip().upper()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {"full_name": full_name, "email": email, "currency": currency}

        if len(full_name) < 2 or len(full_name) > 120:
            flash("Please enter your full name (2-120 characters).", "error")
            return render_template("auth/register.html", form=form_data, currencies=CURRENCY_SYMBOLS), 400

        if not validate_email(email):
            flash("Please enter a valid email address.", "error")
            return render_template("auth/register.html", form=form_data, currencies=CURRENCY_SYMBOLS), 400

        if currency not in CURRENCY_SYMBOLS:
            currency = "USD"

        pw_err = validate_password(password)
        if pw_err:
            flash(pw_err, "error")
            return render_template("auth/register.html", form=form_data, currencies=CURRENCY_SYMBOLS), 400

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("auth/register.html", form=form_data, currencies=CURRENCY_SYMBOLS), 400

        existing = fetch_one("SELECT id FROM users WHERE email = %s", (email,))
        if existing:
            flash("An account with this email already exists. Please log in.", "error")
            return render_template("auth/register.html", form=form_data, currencies=CURRENCY_SYMBOLS), 409

        pw_hash = generate_password_hash(password)
        with db_cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO users (full_name, email, password_hash, currency)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (full_name, email, pw_hash, currency),
            )
            new_user_id = cur.fetchone()["id"]

            # Create a default active residential tariff so bill estimates work immediately
            default_rate = 8.00 if currency == "INR" else (24.0 if currency == "JPY" else 0.16)
            default_fixed = 150.00 if currency == "INR" else 10.00
            cur.execute(
                """
                INSERT INTO tariff
                    (user_id, name, rate_per_kwh, fixed_monthly_charge, tax_percent, currency, is_active, effective_from)
                VALUES (%s, 'Standard Residential Tariff', %s, %s, 5.00, %s, TRUE, %s)
                """,
                (new_user_id, default_rate, default_fixed, currency, date.today()),
            )

        session.clear()
        session.permanent = True
        session["user_id"] = new_user_id
        flash(f"Welcome to WattWise, {full_name}! Add your appliances to start tracking.", "success")
        return redirect(url_for("dashboard.index"))

    return render_template("auth/register.html", form=form_data, currencies=CURRENCY_SYMBOLS)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("user") is not None:
        return redirect(url_for("dashboard.index"))

    email_prefill = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"
        email_prefill = email

        if not email or not password:
            flash("Please provide both email and password.", "error")
            return render_template(
                "auth/login.html",
                email=email_prefill,
                demo_email=DEMO_USER_EMAIL,
                demo_password=DEMO_USER_PASSWORD,
            ), 400

        user = fetch_one(
            "SELECT id, full_name, password_hash FROM users WHERE email = %s",
            (email,),
        )
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template(
                "auth/login.html",
                email=email_prefill,
                demo_email=DEMO_USER_EMAIL,
                demo_password=DEMO_USER_PASSWORD,
            ), 401

        session.clear()
        session.permanent = remember
        session["user_id"] = user["id"]
        flash(f"Welcome back, {user['full_name']}.", "success")

        next_url = request.args.get("next") or request.form.get("next") or ""
        if next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for("dashboard.index"))

    return render_template(
        "auth/login.html",
        email=email_prefill,
        demo_email=DEMO_USER_EMAIL,
        demo_password=DEMO_USER_PASSWORD,
    )


@auth_bp.route("/demo-login", methods=["POST"])
def demo_login():
    """Instant one-click sign-in to the pre-populated demo household."""
    conn = get_db()
    demo_id = ensure_demo_user(conn)
    session.clear()
    session.permanent = True
    session["user_id"] = demo_id
    flash("Signed in to the WattWise Live Demo workspace (Alex Mercer).", "success")
    return redirect(url_for("dashboard.index"))


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out securely.", "info")
    return redirect(url_for("main.landing"))
