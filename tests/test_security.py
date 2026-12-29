from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from flask import redirect

from app import HSTS_HEADER_VALUE, MIN_SECRET_KEY_LENGTH, create_app

TEST_SECRET_KEY = "test-secret-key-32-characters!!x"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def _assert_browser_security_headers(response, *, expect_hsts: bool) -> None:
    for header, value in SECURITY_HEADERS.items():
        assert response.headers[header] == value

    csp = response.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "base-uri 'self'" in csp
    assert "form-action 'self'" in csp
    assert "https://fonts.googleapis.com" in csp
    assert "https://fonts.gstatic.com" in csp
    assert "'nonce-" in csp

    if expect_hsts:
        assert response.headers["Strict-Transport-Security"] == HSTS_HEADER_VALUE
    else:
        assert "Strict-Transport-Security" not in response.headers


def _make_app(
    tmp_path: Path,
    fixture_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    **env: str | None,
):
    csv_path = tmp_path / "iodine.csv"
    shutil.copyfile(fixture_dir / "iodine_small.csv", csv_path)
    db_path = tmp_path / "test.db"

    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)
    for key, value in env.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)

    return create_app(csv_path=str(csv_path), db_path=str(db_path))


def test_security_headers_on_html_and_api(client):
    for path in ("/", "/health", "/api/search?q=milk", "/static/style.css"):
        response = client.get(path)
        assert response.status_code == 200
        _assert_browser_security_headers(response, expect_hsts=False)


def test_security_headers_on_error_and_redirect(app, client):
    @app.get("/legacy-home")
    def legacy_home():
        return redirect("/")

    missing = client.get("/does-not-exist")
    assert missing.status_code == 404
    _assert_browser_security_headers(missing, expect_hsts=False)

    method_not_allowed = client.post("/health")
    assert method_not_allowed.status_code == 405
    _assert_browser_security_headers(method_not_allowed, expect_hsts=False)

    redirected = client.get("/legacy-home", follow_redirects=False)
    assert redirected.status_code in {301, 302, 308}
    _assert_browser_security_headers(redirected, expect_hsts=False)


def test_index_script_nonce_matches_csp(client):
    response = client.get("/")
    csp = response.headers["Content-Security-Policy"]
    nonce = csp.split("'nonce-", 1)[1].split("'", 1)[0]
    assert nonce
    assert f'nonce="{nonce}"'.encode() in response.data


def test_hsts_when_forwarded_proto_is_https(client):
    response = client.get("/", headers={"X-Forwarded-Proto": "https"})
    assert response.status_code == 200
    _assert_browser_security_headers(response, expect_hsts=True)


def test_hsts_on_https_error_response(client):
    response = client.get(
        "/does-not-exist",
        headers={"X-Forwarded-Proto": "https"},
    )
    assert response.status_code == 404
    _assert_browser_security_headers(response, expect_hsts=True)


def test_missing_secret_key_refuses_to_start(
    tmp_path: Path, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    with pytest.raises(RuntimeError, match="SECRET_KEY is required"):
        _make_app(tmp_path, fixture_dir, monkeypatch)


def test_short_secret_key_refuses_to_start(
    tmp_path: Path, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    short_key = "x" * (MIN_SECRET_KEY_LENGTH - 1)
    with pytest.raises(RuntimeError, match="at least 32 characters"):
        _make_app(tmp_path, fixture_dir, monkeypatch, SECRET_KEY=short_key)


def test_development_flag_allows_missing_secret_key(
    tmp_path: Path, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    app = _make_app(
        tmp_path,
        fixture_dir,
        monkeypatch,
        APP_ENV="development",
    )
    assert app.secret_key
    assert app.config["SESSION_COOKIE_SECURE"] is False


def test_flask_debug_flag_allows_short_secret_key(
    tmp_path: Path, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    app = _make_app(
        tmp_path,
        fixture_dir,
        monkeypatch,
        FLASK_DEBUG="1",
        SECRET_KEY="short",
    )
    assert app.secret_key == "short"


def test_valid_secret_key_starts_without_dev_flag(
    tmp_path: Path, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    app = _make_app(
        tmp_path,
        fixture_dir,
        monkeypatch,
        SECRET_KEY=TEST_SECRET_KEY,
    )
    assert app.secret_key == TEST_SECRET_KEY
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_session_cookie_secure_by_default_outside_development(
    tmp_path: Path, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    app = _make_app(
        tmp_path,
        fixture_dir,
        monkeypatch,
        SECRET_KEY=TEST_SECRET_KEY,
    )
    client = app.test_client()
    search = client.get("/api/search?q=milk", base_url="https://localhost")
    food_id = search.get_json()[0]["id"]
    response = client.post(
        "/api/tracker/add",
        json={"food_id": food_id},
        base_url="https://localhost",
    )
    cookie = response.headers.get("Set-Cookie", "")
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
