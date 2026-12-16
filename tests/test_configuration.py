from secrets import token_urlsafe

import pytest


@pytest.fixture
def application_environment(monkeypatch, tmp_path):
    settings = {
        "APP_ENV_FILE": str(tmp_path / "does-not-exist.env"),
        "APP_ENV": "production",
        "DB_HOST": "database.invalid",
        "DB_PORT": "3306",
        "DB_NAME": "schema_for_configuration_test",
        "DB_USER": "configuration_test",
        "DB_PASSWORD": token_urlsafe(24),
        "SECRET_KEY": token_urlsafe(32),
        "PORT": "8000",
    }
    monkeypatch.delenv("DB_SSL_CA", raising=False)
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    return settings


def test_missing_required_settings_are_detected(application_environment, monkeypatch):
    from config import settings

    monkeypatch.delenv("DB_PASSWORD")
    with pytest.raises(RuntimeError, match="DB_PASSWORD"):
        settings()


def test_invalid_port_is_rejected(application_environment, monkeypatch):
    from config import settings

    monkeypatch.setenv("DB_PORT", "65536")
    with pytest.raises(RuntimeError, match="DB_PORT"):
        settings()


def test_production_session_and_security_headers(application_environment):
    from main import create_app

    app = create_app()
    assert app.config["SESSION_COOKIE_SECURE"]
    assert app.config["SESSION_COOKIE_HTTPONLY"]
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    response = app.test_client().get("/login", headers={"X-Forwarded-Proto": "https"})
    assert response.status_code == 200
    cookie = response.headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
