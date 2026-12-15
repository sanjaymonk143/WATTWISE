"""Public landing page and healthcheck routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template

from app.db import fetch_one

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def landing():
    return render_template("landing.html")


@main_bp.route("/health")
def health():
    try:
        row = fetch_one("SELECT 1 AS ok")
        return jsonify({"status": "healthy", "database": "connected" if row else "unknown"}), 200
    except Exception as exc:
        return jsonify({"status": "unhealthy", "error": str(exc)}), 500
