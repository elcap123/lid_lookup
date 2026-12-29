from __future__ import annotations

import os
import secrets
from typing import Optional

from flask import Flask, Response, g, request
from werkzeug.middleware.proxy_fix import ProxyFix

from controllers.food_controller import create_food_api
from controllers.tracker_controller import create_tracker_api
from data.food_store import init_db
from views.main_view import create_main_view

MIN_SECRET_KEY_LENGTH = 32
DEV_SECRET_FALLBACK = "dev-secret-change-me-not-for-production"
HSTS_HEADER_VALUE = "max-age=15552000; includeSubDomains"
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=()"
GOOGLE_FONTS_STYLE = "https://fonts.googleapis.com"
GOOGLE_FONTS_FONT = "https://fonts.gstatic.com"


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def is_development() -> bool:
    if _env_flag("FLASK_DEBUG"):
        return True
    return os.environ.get("APP_ENV", "").strip().lower() == "development"


def resolve_secret_key() -> str:
    secret_key = os.environ.get("SECRET_KEY", "")
    if len(secret_key) >= MIN_SECRET_KEY_LENGTH:
        return secret_key
    if is_development():
        return secret_key or DEV_SECRET_FALLBACK
    if not secret_key:
        raise RuntimeError(
            "SECRET_KEY is required and must be at least "
            f"{MIN_SECRET_KEY_LENGTH} characters. "
            "Set FLASK_DEBUG=1 or APP_ENV=development for local development."
        )
    raise RuntimeError(
        f"SECRET_KEY must be at least {MIN_SECRET_KEY_LENGTH} characters."
    )


def session_cookie_secure() -> bool:
    raw = os.environ.get("SESSION_COOKIE_SECURE")
    if raw is not None and raw.strip() != "":
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    return not is_development()


def build_content_security_policy(nonce: str) -> str:
    script_src = "'self'"
    if nonce:
        script_src = f"{script_src} 'nonce-{nonce}'"
    directives = [
        "default-src 'self'",
        f"script-src {script_src}",
        f"style-src 'self' {GOOGLE_FONTS_STYLE}",
        f"font-src 'self' {GOOGLE_FONTS_FONT}",
        "img-src 'self'",
        "connect-src 'self'",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ]
    return "; ".join(directives)


def create_app(
    *,
    csv_path: Optional[str] = None,
    db_path: Optional[str] = None,
) -> Flask:
    app = Flask(__name__)
    app.secret_key = resolve_secret_key()
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = session_cookie_secure()

    # Trust one proxy hop so Cloudflare Tunnel / cloudflared HTTPS is visible
    # to request.is_secure for HSTS.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    base_dir = os.path.dirname(__file__)
    resolved_csv_path = csv_path or os.path.join(base_dir, "iodine_data.csv")
    resolved_db_path = db_path or os.path.join(base_dir, "iodine.db")
    food_repo = init_db(resolved_csv_path, resolved_db_path)

    app.register_blueprint(create_main_view(food_repo))
    app.register_blueprint(create_food_api(food_repo))
    app.register_blueprint(create_tracker_api(food_repo))

    @app.before_request
    def assign_csp_nonce() -> None:
        g.csp_nonce = secrets.token_urlsafe(16)

    @app.context_processor
    def inject_csp_nonce() -> dict[str, str]:
        return {"csp_nonce": getattr(g, "csp_nonce", "")}

    @app.after_request
    def set_security_headers(response: Response) -> Response:
        nonce = getattr(g, "csp_nonce", "")
        response.headers["Content-Security-Policy"] = build_content_security_policy(
            nonce
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = PERMISSIONS_POLICY
        if request.is_secure:
            response.headers["Strict-Transport-Security"] = HSTS_HEADER_VALUE
        elif "Strict-Transport-Security" in response.headers:
            del response.headers["Strict-Transport-Security"]
        return response

    return app


if __name__ == "__main__":
    os.environ.setdefault("APP_ENV", "development")
    os.environ.setdefault("SESSION_COOKIE_SECURE", "0")
    create_app().run(debug=True, port=5001)
