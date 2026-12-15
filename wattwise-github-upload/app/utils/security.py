"""Authentication, CSRF protection, and input validation helpers."""

from __future__ import annotations

import hmac
import re
import secrets
from functools import wraps

from flask import abort, flash, g, jsonify, redirect, request, session, url_for

from app.db import fetch_one

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def get_csrf_token() -> str:
    """Return or generate a per-session CSRF token."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def verify_csrf_token() -> None:
    """Validate CSRF token on state-changing requests."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        session_token = session.get("_csrf_token", "")
        provided = (
            request.form.get("csrf_token")
            or request.headers.get("X-CSRF-Token")
            or ""
        )
        if not session_token or not hmac.compare_digest(session_token, provided):
            if request.path.startswith("/api/") or request.is_json:
                abort(403, description="Invalid or missing CSRF token.")
            abort(403)


def load_logged_in_user() -> None:
    """Load current user record into g.user if session contains user_id."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return

    user = fetch_one(
        """
        SELECT id, full_name, email, currency, monthly_budget_kwh,
               monthly_budget_amount, timezone, created_at
        FROM users
        WHERE id = %s
        """,
        (user_id,),
    )
    if user is None:
        session.clear()
        g.user = None
    else:
        g.user = user


def login_required(view):
    """Require an authenticated user for a route."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("user") is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            flash("Please sign in to access your WattWise workspace.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def validate_email(email: str) -> bool:
    return bool(email and len(email) <= 255 and EMAIL_RE.match(email))


def validate_password(password: str) -> str | None:
    """Return error message if password is too weak, else None."""
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must be 128 characters or fewer."
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "Password must include at least one letter and one number."
    return None
