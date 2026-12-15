"""WattWise Flask application factory."""

from __future__ import annotations

import atexit
from datetime import datetime

from flask import Flask, jsonify, render_template, request

from app.config import Config
from app.db import close_pool, init_db, init_pool, teardown_db
from app.routes.appliances import appliances_bp
from app.routes.auth import auth_bp
from app.routes.dashboard import dashboard_bp
from app.routes.main import main_bp
from app.routes.profile import profile_bp
from app.routes.reports import reports_bp
from app.routes.settings import settings_bp
from app.routes.usage import usage_bp
from app.utils.calculations import currency_symbol
from app.utils.security import get_csrf_token, load_logged_in_user, verify_csrf_token


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(config_class)

    # Register connection pool & teardown
    init_pool(app)
    app.teardown_appcontext(teardown_db)
    atexit.register(close_pool)

    # Initialize schema and demo user if configured
    if app.config.get("AUTO_INIT_DB", True):
        try:
            init_db(app)
        except Exception as exc:
            app.logger.warning("Database auto-init skipped or failed at startup: %s", exc)

    # Request lifecycle hooks
    app.before_request(load_logged_in_user)
    app.before_request(verify_csrf_token)

    # Template context helpers
    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": get_csrf_token,
            "currency_symbol": currency_symbol,
            "current_year": datetime.now().year,
        }

    # Register Blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(appliances_bp)
    app.register_blueprint(usage_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(settings_bp)

    # Error handlers
    def _error_response(code: int, title: str, message: str):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": title, "message": message}), code
        return render_template(f"errors/{code}.html", title=title, message=message), code

    @app.errorhandler(400)
    def bad_request(e):
        return _error_response(400, "Bad Request", str(e.description))

    @app.errorhandler(403)
    def forbidden(e):
        return _error_response(403, "Access Forbidden", "Your security session token expired or permission was denied.")

    @app.errorhandler(404)
    def not_found(_e):
        return _error_response(404, "Page Not Found", "The page or resource you requested does not exist.")

    @app.errorhandler(500)
    def server_error(_e):
        return _error_response(500, "Server Error", "An unexpected error occurred while processing your request.")

    return app
